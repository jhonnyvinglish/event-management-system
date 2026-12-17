"""
Firebase Cloud Firestore Sync Service
KLS VDIT Event Management System

Provides Dual-Write Cloud Firestore Enterprise persistence alongside local SQLite:
- Reads credentials dynamically from `.env` or environment variables:
  * FIREBASE_PROJECT_ID
  * FIREBASE_DATABASE_ID (defaults to 'campus-events-db' for Firestore Enterprise)
  * FIREBASE_LOCATION (defaults to 'asia-south1')
  * FIREBASE_SERVICE_ACCOUNT_PATH or FIREBASE_SERVICE_ACCOUNT_JSON
  * Or FIRESTORE_EMULATOR_HOST for local Firebase Emulator Suite
- Strips sensitive local-only fields (`password`, `code_hash`, `file_path`, `auth_hmac_secret`)
  before mirroring records to Firestore.
- Gracefully degrades without blocking local SQLite writes when credentials are absent or offline.
"""

import json
import os
import threading
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional, Tuple

from google.cloud import firestore
from google.oauth2 import service_account

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_FILE_PATH = os.path.join(BASE_DIR, ".env")

DEFAULT_FIRESTORE_DATABASE_ID = "(default)"
DEFAULT_FIRESTORE_LOCATION = "asia-south1"

_CLIENT_LOCK = threading.Lock()
_CACHED_CLIENT: Optional[Any] = None
_CACHED_CONFIG_SIG: Optional[Tuple[str, str, str, str, str]] = None
_TEST_CLIENT_OVERRIDE: Optional[Any] = None
_LAST_ERROR: Optional[str] = None
_LAST_SYNC_AT: Optional[str] = None
_ENV_MTIME: Optional[float] = None

# Ordered (table_name, collection_name, primary_key_col) for full SQLite -> Firestore backfill
SYNC_TABLE_SPECS: List[Tuple[str, str, str]] = [
    ("users", "users", "usn"),
    ("admins", "admins", "admin_id"),
    ("staff", "staff", "staff_id"),
    ("students", "students", "usn"),
    ("events", "events", "event_id"),
    ("created_by", "created_by", "event_id"),
    ("registrations", "registrations", "reg_id"),
    ("joined_by", "joined_by", "reg_id"),
    ("upi_orders", "upi_orders", "order_id"),
    ("payment_orders", "payment_orders", "internal_order_id"),
    ("razorpay_webhook_events", "razorpay_webhook_events", "event_key"),
    ("payments", "payments", "payment_id"),
    ("feedback", "feedback", "feedback_id"),
    ("sus_evaluations", "sus_evaluations", "id"),
    ("notifications", "notifications", "id"),
    ("broadcast_messages", "broadcast_messages", "message_id"),
    ("email_logs", "email_logs", "log_id"),
    ("id_documents", "id_documents", "doc_id"),
    ("registration_slots", "registration_slots", "slot_id"),
    ("app_settings", "app_settings", "key"),
]


def _refresh_dotenv():
    """Reload `.env` keys if the file was created or updated on disk."""
    global _ENV_MTIME
    if not os.path.exists(ENV_FILE_PATH):
        return
    try:
        mtime = os.path.getmtime(ENV_FILE_PATH)
        if _ENV_MTIME is not None and mtime == _ENV_MTIME:
            return
        _ENV_MTIME = mtime
        with open(ENV_FILE_PATH, "r", encoding="utf-8") as fh:
            for raw in fh:
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip()
                if len(v) >= 2 and v[0] == v[-1] and v[0] in ('"', "'"):
                    v = v[1:-1]
                if k:
                    os.environ[k] = v
    except Exception:
        pass


def _resolve_config() -> Dict[str, str]:
    _refresh_dotenv()
    project_id = (
        os.environ.get("FIREBASE_PROJECT_ID")
        or os.environ.get("GOOGLE_CLOUD_PROJECT")
        or ""
    ).strip()
    database_id = (
        os.environ.get("FIREBASE_DATABASE_ID") or DEFAULT_FIRESTORE_DATABASE_ID
    ).strip() or DEFAULT_FIRESTORE_DATABASE_ID
    location = (
        os.environ.get("FIREBASE_LOCATION") or DEFAULT_FIRESTORE_LOCATION
    ).strip() or DEFAULT_FIRESTORE_LOCATION
    sa_path = (
        os.environ.get("FIREBASE_SERVICE_ACCOUNT_PATH")
        or os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
        or ""
    ).strip()
    sa_json = os.environ.get("FIREBASE_SERVICE_ACCOUNT_JSON", "").strip()
    emulator_host = os.environ.get("FIRESTORE_EMULATOR_HOST", "").strip()

    if sa_path and not os.path.isabs(sa_path):
        candidate = os.path.join(BASE_DIR, sa_path)
        if os.path.exists(candidate):
            sa_path = candidate

    # Infer project_id from service account JSON if FIREBASE_PROJECT_ID was omitted
    if not project_id and sa_json:
        try:
            project_id = str(json.loads(sa_json).get("project_id") or "").strip()
        except Exception:
            pass
    if not project_id and sa_path and os.path.isfile(sa_path):
        try:
            with open(sa_path, "r", encoding="utf-8") as fh:
                project_id = str(json.load(fh).get("project_id") or "").strip()
        except Exception:
            pass

    return {
        "project_id": project_id,
        "database_id": database_id,
        "location": location,
        "sa_path": sa_path,
        "sa_json": sa_json,
        "emulator_host": emulator_host,
    }


def _config_signature(cfg: Dict[str, str]) -> Tuple[str, str, str, str, str]:
    return (
        cfg["project_id"],
        cfg["database_id"],
        cfg["sa_path"],
        cfg["sa_json"][:32],
        cfg["emulator_host"],
    )


def get_firestore_client():
    """Return a cached Cloud Firestore client when configured, or None otherwise."""
    global _CACHED_CLIENT, _CACHED_CONFIG_SIG, _LAST_ERROR
    if _TEST_CLIENT_OVERRIDE is not None:
        return _TEST_CLIENT_OVERRIDE
    if os.environ.get("FIREBASE_SYNC_DISABLED", "").strip().lower() in ("1", "true", "yes"):
        return None

    cfg = _resolve_config()
    sig = _config_signature(cfg)

    with _CLIENT_LOCK:
        if _CACHED_CLIENT is not None and _CACHED_CONFIG_SIG == sig:
            return _CACHED_CLIENT

        creds = None
        if cfg["sa_json"]:
            try:
                info = json.loads(cfg["sa_json"])
                creds = service_account.Credentials.from_service_account_info(info)
            except Exception as exc:
                _LAST_ERROR = f"Invalid FIREBASE_SERVICE_ACCOUNT_JSON: {exc}"
                return None
        elif cfg["sa_path"]:
            if not os.path.isfile(cfg["sa_path"]):
                _LAST_ERROR = f"Service account file not found: {cfg['sa_path']}"
                return None
            try:
                creds = service_account.Credentials.from_service_account_file(cfg["sa_path"])
            except Exception as exc:
                _LAST_ERROR = f"Unable to load service account file: {exc}"
                return None
        elif not cfg["emulator_host"]:
            # Neither service account nor emulator configured
            return None

        project = cfg["project_id"] or ("demo-kls-vdit-events" if cfg["emulator_host"] else "")
        if not project:
            _LAST_ERROR = "FIREBASE_PROJECT_ID is required to connect to Cloud Firestore."
            return None

        try:
            if creds is not None:
                client = firestore.Client(
                    project=project,
                    credentials=creds,
                    database=cfg["database_id"],
                )
            else:
                # Firestore Emulator path
                client = firestore.Client(
                    project=project,
                    database=cfg["database_id"],
                )
            _CACHED_CLIENT = client
            _CACHED_CONFIG_SIG = sig
            _LAST_ERROR = None
            return _CACHED_CLIENT
        except Exception as exc:
            _LAST_ERROR = str(exc)
            return None


def set_firestore_client_for_testing(client: Optional[Any], sig: Optional[Tuple[str, str, str, str, str]] = None):
    """Inject or clear a mock Firestore client for isolated automated tests."""
    global _TEST_CLIENT_OVERRIDE, _LAST_ERROR
    with _CLIENT_LOCK:
        _TEST_CLIENT_OVERRIDE = client
        _LAST_ERROR = None


def _sanitize_record(collection: str, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Strip sensitive/local-only fields and normalize values for Firestore storage."""
    clean = dict(data or {})
    if collection == "users":
        clean.pop("password", None)
    elif collection == "admins":
        clean.pop("password", None)
    elif collection == "password_resets":
        clean.pop("code_hash", None)
    elif collection == "id_documents":
        clean.pop("file_path", None)
    elif collection == "app_settings":
        if str(clean.get("key") or "") == "auth_hmac_secret":
            return None
    elif collection == "upi_orders":
        raw_members = clean.pop("member_doc_ids_json", None)
        if raw_members is not None and "member_doc_ids" not in clean:
            try:
                clean["member_doc_ids"] = json.loads(raw_members) if isinstance(raw_members, str) else list(raw_members)
            except Exception:
                clean["member_doc_ids"] = []
    elif collection == "notifications":
        if "recipient_id" not in clean and clean.get("usn"):
            clean["recipient_id"] = clean["usn"]
        if not clean.get("notification_id") and clean.get("id") is not None:
            clean["notification_id"] = f"NOTIF-{clean['id']}"
    elif collection == "broadcast_messages":
        raw_targets = clean.pop("target_user_ids_json", None)
        if raw_targets is not None and "target_user_ids" not in clean:
            try:
                clean["target_user_ids"] = json.loads(raw_targets) if isinstance(raw_targets, str) else list(raw_targets)
            except Exception:
                clean["target_user_ids"] = []
    elif collection == "email_logs":
        # Avoid inflating Firestore documents with redundant full HTML copies
        clean.pop("html_body", None)
    elif collection == "payment_orders":
        clean.pop("razorpay_signature", None)
        raw_members = clean.pop("member_doc_ids_json", None)
        if raw_members is not None and "member_doc_ids" not in clean:
            try:
                clean["member_doc_ids"] = json.loads(raw_members) if isinstance(raw_members, str) else list(raw_members)
            except Exception:
                clean["member_doc_ids"] = []
        raw_tids = clean.pop("ticket_ids_json", None)
        if raw_tids is not None and "ticket_ids" not in clean:
            try:
                clean["ticket_ids"] = json.loads(raw_tids) if isinstance(raw_tids, str) else list(raw_tids)
            except Exception:
                clean["ticket_ids"] = []

    out: Dict[str, Any] = {}
    for k, v in clean.items():
        if isinstance(v, (str, int, float, bool, list, dict)) or v is None:
            out[k] = v
        else:
            out[k] = str(v)
    out["_synced_at"] = datetime.utcnow().isoformat() + "Z"
    return out


def sync_document(collection: str, doc_id: Any, data: Dict[str, Any]) -> bool:
    """Upsert a single sanitized document into Cloud Firestore. Returns True if synced."""
    global _LAST_ERROR, _LAST_SYNC_AT
    if not doc_id and doc_id != 0:
        return False
    client = get_firestore_client()
    if client is None:
        return False
    payload = _sanitize_record(collection, data)
    if payload is None:
        return False
    try:
        safe_id = str(doc_id).replace("/", "_")
        doc_ref = client.collection(collection).document(safe_id)
        if _TEST_CLIENT_OVERRIDE is None and isinstance(client, firestore.Client):
            doc_ref.set(payload, merge=True, timeout=4.0)
        else:
            doc_ref.set(payload, merge=True)
        _LAST_SYNC_AT = datetime.utcnow().isoformat() + "Z"
        _LAST_ERROR = None
        return True
    except Exception as exc:
        _LAST_ERROR = f"Firestore write failed ({collection}/{doc_id}): {exc}"
        return False


def delete_document(collection: str, doc_id: Any) -> bool:
    """Delete a single document from Cloud Firestore."""
    global _LAST_ERROR, _LAST_SYNC_AT
    if not doc_id and doc_id != 0:
        return False
    client = get_firestore_client()
    if client is None:
        return False
    try:
        safe_id = str(doc_id).replace("/", "_")
        doc_ref = client.collection(collection).document(safe_id)
        if _TEST_CLIENT_OVERRIDE is None and isinstance(client, firestore.Client):
            doc_ref.delete(timeout=4.0)
        else:
            doc_ref.delete()
        _LAST_SYNC_AT = datetime.utcnow().isoformat() + "Z"
        _LAST_ERROR = None
        return True
    except Exception as exc:
        _LAST_ERROR = f"Firestore delete failed ({collection}/{doc_id}): {exc}"
        return False


def sync_sqlite_query_to_firestore(cursor, collection: str, pk_col: str, sql: str, params: Iterable[Any] = ()) -> int:
    """Fetch matching SQLite rows on an active cursor and mirror each to Firestore."""
    client = get_firestore_client()
    if client is None:
        return 0
    cursor.execute(sql, tuple(params))
    rows = cursor.fetchall()
    synced = 0
    for r in rows:
        row_dict = dict(r)
        pk_val = row_dict.get(pk_col)
        if pk_val is not None and sync_document(collection, pk_val, row_dict):
            synced += 1
    return synced


def delete_firestore_by_field(collection: str, field: str, value: Any) -> int:
    """Delete Firestore documents matching `field == value` (e.g., cascade cleanup)."""
    global _LAST_ERROR, _LAST_SYNC_AT
    client = get_firestore_client()
    if client is None:
        return 0
    try:
        docs = list(client.collection(collection).where(field, "==", value).stream())
        for d in docs:
            d.reference.delete()
        if docs:
            _LAST_SYNC_AT = datetime.utcnow().isoformat() + "Z"
        _LAST_ERROR = None
        return len(docs)
    except Exception as exc:
        _LAST_ERROR = f"Firestore query delete failed ({collection}.{field}={value}): {exc}"
        return 0


def backfill_all_from_sqlite(conn_factory) -> Dict[str, Any]:
    """Mirror all non-secret SQLite tables into Cloud Firestore collections."""
    global _LAST_ERROR, _LAST_SYNC_AT
    client = get_firestore_client()
    if client is None:
        return {
            "success": False,
            "connected": False,
            "synced_counts": {},
            "total_synced": 0,
            "error": _LAST_ERROR or "Firebase credentials are not configured.",
        }

    conn = conn_factory()
    cur = conn.cursor()
    counts: Dict[str, int] = {}
    total = 0
    try:
        for table_name, collection, pk_col in SYNC_TABLE_SPECS:
            cur.execute(f"SELECT * FROM {table_name}")
            rows = cur.fetchall()
            col_synced = 0
            for r in rows:
                row_dict = dict(r)
                pk_val = row_dict.get(pk_col)
                if pk_val is not None:
                    # Skip non-syncable settings cleanly without aborting backfill
                    if collection == "app_settings" and str(row_dict.get("key") or "") == "auth_hmac_secret":
                        continue
                    if sync_document(collection, pk_val, row_dict):
                        col_synced += 1
                    else:
                        return {
                            "success": False,
                            "connected": True,
                            "synced_counts": counts,
                            "total_synced": total,
                            "error": _LAST_ERROR or f"Firestore write failed on {collection}/{pk_val}.",
                        }
            counts[collection] = col_synced
            total += col_synced
        _LAST_SYNC_AT = datetime.utcnow().isoformat() + "Z"
        _LAST_ERROR = None
        return {
            "success": True,
            "connected": True,
            "synced_counts": counts,
            "total_synced": total,
        }
    except Exception as exc:
        _LAST_ERROR = f"Backfill failed: {exc}"
        return {
            "success": False,
            "connected": True,
            "synced_counts": counts,
            "total_synced": total,
            "error": str(exc),
        }
    finally:
        conn.close()


def trigger_async_backfill(conn_factory):
    """Run startup backfill in a background daemon thread so app startup never blocks."""
    if get_firestore_client() is None:
        return
    threading.Thread(
        target=backfill_all_from_sqlite,
        args=(conn_factory,),
        daemon=True,
        name="firestore-startup-sync",
    ).start()


def get_firestore_status() -> Dict[str, Any]:
    """Return runtime status of the Firebase Cloud Firestore Enterprise integration."""
    cfg = _resolve_config()
    has_service_account = bool(cfg["sa_json"] or (cfg["sa_path"] and os.path.isfile(cfg["sa_path"])))
    has_emulator = bool(cfg["emulator_host"])
    client = get_firestore_client()
    mode = (
        "emulator"
        if (client is not None and has_emulator)
        else ("cloud_firestore" if client is not None else "unconfigured")
    )
    edition = (
        os.environ.get("FIREBASE_FIRESTORE_EDITION")
        or ("standard" if cfg["database_id"] == "(default)" else "enterprise")
    ).strip().lower()
    return {
        "enabled": client is not None,
        "connected": client is not None,
        "mode": mode,
        "edition": edition,
        "project_id": cfg["project_id"] or None,
        "database_id": cfg["database_id"],
        "location": cfg["location"],
        "has_service_account": has_service_account,
        "has_emulator": has_emulator,
        "collections": [spec[1] for spec in SYNC_TABLE_SPECS],
        "last_sync_at": _LAST_SYNC_AT,
        "last_error": _LAST_ERROR,
    }


def start_firestore_realtime_listener(collection_name: str, on_change_callback):
    """
    Attach a Cloud Firestore `on_snapshot` real-time listener to `collection_name` when configured.
    Returns the active watch handle (with `.unsubscribe()`) or None if Firestore is offline.
    """
    client = get_firestore_client()
    if client is None or not callable(on_change_callback):
        return None
    try:
        def _snapshot_handler(col_snapshot, changes, read_time):
            for change in changes or []:
                try:
                    ctype = str(getattr(change.type, "name", change.type) or "").upper()
                    doc_snap = change.document
                    doc_data = doc_snap.to_dict() if doc_snap else {}
                    on_change_callback(ctype, doc_snap.id if doc_snap else "", doc_data or {})
                except Exception:
                    pass

        return client.collection(collection_name).on_snapshot(_snapshot_handler)
    except Exception as exc:
        logger_msg = str(exc)
        global _LAST_ERROR
        _LAST_ERROR = f"Firestore listener error ({collection_name}): {logger_msg}"
        return None
