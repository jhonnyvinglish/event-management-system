"""
Database Module for KLS VDIT Event Management System
SQLite-based persistent storage for Events, Users, Registrations, Attendance, Notifications, and Feedback.
Automatically seeds initial data from dataset CSVs.
"""

import sqlite3
import os
import csv
import json
import secrets
import threading
import bcrypt
from typing import Optional
from datetime import datetime, timedelta

from .firebase_service import (
    sync_document as _fb_sync_document,
    sync_sqlite_query_to_firestore as _fb_sync_query,
    trigger_async_backfill as _fb_trigger_async_backfill,
)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "backend", "event_system.db")
DATASET_DIR = os.path.join(BASE_DIR, "dataset")
ID_UPLOAD_DIR = os.path.join(BASE_DIR, "backend", "uploads", "id_documents")

REGISTRATION_LOCK = threading.Lock()

ID_DOC_TYPE_LABELS = {
    "college_id": "College ID Card",
    "aadhaar": "Aadhaar Card",
    "pan": "PAN Card",
    "govt_id": "Government ID",
}
STUDENT_ALLOWED_ID_DOCS = ("college_id",)
PARTICIPANT_ALLOWED_ID_DOCS = ("aadhaar", "pan", "govt_id", "college_id")


def normalize_id_doc_type(raw_type: Optional[str]) -> str:
    """Normalize client-provided ID document type into canonical storage keys."""
    val = str(raw_type or "").strip().lower().replace("-", "_").replace(" ", "_")
    aliases = {
        "college": "college_id",
        "college_id_card": "college_id",
        "clg_id": "college_id",
        "aadhar": "aadhaar",
        "aadhaar_card": "aadhaar",
        "pan_card": "pan",
        "government_id": "govt_id",
        "gov_id": "govt_id",
    }
    return aliases.get(val, val)


def normalize_department_name(raw_dept: Optional[str]) -> str:
    """Normalize department labels so values like 'Faculty CSE' map cleanly to 'CSE'."""
    val = " ".join(str(raw_dept or "").strip().split())
    if not val:
        return "General"
    low = val.lower()
    if low in ("faculty cse", "cse faculty", "cse"):
        return "CSE"
    if low.startswith("faculty ") and len(low) > 8:
        stripped = val[8:].strip()
        return normalize_department_name(stripped) if stripped else "General"
    if low in ("ai & ml", "aiml", "ai&ml", "cse (ai & ml)"):
        return "AI & ML"
    if low in ("ece", "e&c"):
        return "ECE"
    if low in ("mech", "me", "mechanical"):
        return "MECH"
    if low in ("civil", "cv"):
        return "CIVIL"
    return val


def resolve_user_college(
    college_val: Optional[str],
    role: Optional[str] = None,
    email: Optional[str] = None,
    department: Optional[str] = None,
) -> str:
    """Resolve display college/institution name for campus or external participant accounts."""
    explicit = str(college_val or "").strip()
    if explicit:
        return explicit[:120]
    role_lower = str(role or "").strip().lower()
    email_lower = str(email or "").strip().lower()
    if role_lower in ("student", "faculty", "staff", "admin") or email_lower.endswith("@klsvdit.edu.in"):
        return "KLS VDIT, Haliyal"
    dept = str(department or "").strip()
    if dept and dept.lower() not in ("general", "external", "external / guest"):
        return dept[:120]
    return "External Institution"


def validate_user_ticket_quantity(cursor, event_row: dict, usn: str, quantity: int):
    """Validate remaining event slots and per-user min/max ticket bounds."""
    qty = int(quantity)
    if qty < 1:
        raise ValueError("Ticket quantity must be at least 1.")

    event_id = event_row["event_id"]
    reg_cnt = int(event_row.get("registered_count") or 0)
    cap_cnt = int(event_row.get("venue_capacity") or 0)
    rem_slots = max(0, cap_cnt - reg_cnt)
    if rem_slots <= 0:
        raise ValueError("Event registration is full (0 slots remaining).")
    if qty > rem_slots:
        raise ValueError(f"Only {rem_slots} slot(s) remaining for this event.")

    min_tix = max(1, int(event_row.get("min_tickets_per_user") or 1))
    max_tix = max(min_tix, int(event_row.get("max_tickets_per_user") or 20))

    cursor.execute(
        "SELECT COUNT(*) FROM registrations WHERE event_id = ? AND UPPER(usn) = UPPER(?)",
        (event_id, (usn or "").strip()),
    )
    existing_count = int(cursor.fetchone()[0] or 0)

    if existing_count >= max_tix:
        raise ValueError(
            f"Ticket limit reached: Maximum {max_tix} ticket(s) per person allowed for this event."
        )
    if existing_count + qty > max_tix:
        rem_user = max(0, max_tix - existing_count)
        raise ValueError(
            f"Exceeds per-person limit: Maximum {max_tix} ticket(s) allowed per person ({rem_user} remaining for your account)."
        )
    if existing_count + qty < min_tix:
        raise ValueError(
            f"Minimum {min_tix} ticket(s) required per person for this event."
        )
    return qty, min_tix, max_tix


def validate_uploaded_id_for_user(
    cursor,
    user: dict,
    id_document_id: Optional[str],
    allow_any_member_type: bool = False,
):
    """Enforce role-specific ID document upload verification for primary & group attendees."""
    role = str((user or {}).get("role") or "").strip().lower()
    usn = str((user or {}).get("usn") or "").strip()
    clean_doc_id = str(id_document_id or "").strip()

    if not allow_any_member_type and role not in ("student", "participant"):
        if not clean_doc_id:
            return None

    if not clean_doc_id:
        if allow_any_member_type:
            raise ValueError(
                "Please upload ID proof images for all additional attendees (College ID, Aadhaar, PAN, or Government ID)."
            )
        if role == "student":
            raise ValueError("College ID Card image upload is required for students to register.")
        raise ValueError(
            "ID verification required: Please upload an image of your Aadhaar, PAN, Government ID, or College ID."
        )

    cursor.execute("SELECT * FROM id_documents WHERE doc_id = ?", (clean_doc_id,))
    row = cursor.fetchone()
    if not row:
        raise ValueError("Uploaded ID document not found. Please upload your ID image again.")
    doc = dict(row)

    if str(doc.get("usn") or "").strip().upper() != usn.upper():
        raise PermissionError("Unauthorized: Uploaded ID document belongs to a different account.")

    doc_type = normalize_id_doc_type(doc.get("doc_type"))
    if allow_any_member_type:
        if doc_type not in PARTICIPANT_ALLOWED_ID_DOCS:
            raise ValueError("Other member ID proof must be College ID Card, Aadhaar Card, PAN Card, or Government ID.")
    else:
        if role == "student" and doc_type not in STUDENT_ALLOWED_ID_DOCS:
            raise ValueError("Students must upload a valid College ID Card image.")
        if role == "participant" and doc_type not in PARTICIPANT_ALLOWED_ID_DOCS:
            raise ValueError("Participants must upload Aadhaar, PAN, Government ID, or College ID image.")

    file_path = doc.get("file_path") or ""
    if not file_path or not os.path.isfile(file_path):
        raise ValueError("Uploaded ID image file is missing. Please re-upload your ID image.")

    return doc


def validate_group_id_documents(
    cursor,
    user: dict,
    quantity: int,
    primary_doc_id: Optional[str],
    member_doc_ids: Optional[list] = None,
) -> list:
    """
    Validate ID proofs across single or multi-person registrations.
    - Student (qty=1): primary College ID required.
    - Participant (qty=1): primary Aadhaar/PAN/Govt/College ID required.
    - Admin/Faculty (qty=1): primary ID optional.
    - Any role (qty > 1): MUST submit distinct uploaded ID proof documents for the
      remaining (qty - 1) members as well (College ID, Aadhaar, PAN, or Government ID).
    Returns a list of length `quantity` with each ticket's validated doc record.
    """
    qty = max(1, int(quantity or 1))
    primary_doc = validate_uploaded_id_for_user(cursor, user, primary_doc_id, allow_any_member_type=False)
    if qty == 1:
        return [primary_doc]

    cleaned_members = [str(d or "").strip() for d in (member_doc_ids or []) if str(d or "").strip()]
    needed = qty - 1
    if len(cleaned_members) < needed:
        raise ValueError(
            f"Group registration for {qty} people requires submitting {needed} additional ID proof image(s) "
            "for the other attendees (College ID, Aadhaar, PAN, or Government ID)."
        )

    selected_members = cleaned_members[:needed]
    seen_ids = set()
    if primary_doc and primary_doc.get("doc_id"):
        seen_ids.add(primary_doc["doc_id"])

    validated_members = []
    for m_doc_id in selected_members:
        if m_doc_id in seen_ids:
            raise ValueError("Each person in a multi-member registration must have a separate uploaded ID proof image.")
        seen_ids.add(m_doc_id)
        m_doc = validate_uploaded_id_for_user(cursor, user, m_doc_id, allow_any_member_type=True)
        validated_members.append(m_doc)

    return [primary_doc] + validated_members

def get_connection():
    conn = sqlite3.connect(DB_PATH, timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA busy_timeout = 15000")
    return conn


def parse_event_datetime(date_str: str, time_str: str = "10:00 AM"):
    """Parse an event's start date and clock time into a local timezone-naive datetime."""
    raw_date = (date_str or "").strip()
    if not raw_date:
        return None

    parsed_date = None
    date_candidate = raw_date[:10]
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%Y/%m/%d", "%d/%m/%Y"):
        try:
            parsed_date = datetime.strptime(date_candidate, fmt).date()
            break
        except Exception:
            continue
    if parsed_date is None:
        return None

    raw_time = " ".join((time_str or "").strip().upper().split())
    parsed_time = None
    for tfmt in ("%I:%M %p", "%I:%M%p", "%I %p", "%I%p", "%H:%M:%S", "%H:%M"):
        try:
            parsed_time = datetime.strptime(raw_time, tfmt).time()
            break
        except Exception:
            continue
    if parsed_time is None:
        parsed_time = datetime.strptime("10:00 AM", "%I:%M %p").time()

    return datetime.combine(parsed_date, parsed_time)


def compute_end_datetime(start_date: str, time_str: str = "10:00 AM", duration_hours: int = 4):
    """Compute the exact end datetime (start_dt + duration_hours) for an event."""
    start_dt = parse_event_datetime(start_date, time_str)
    if start_dt is None:
        return None
    dur = max(1, int(duration_hours or 4))
    return start_dt + timedelta(hours=dur)


def compute_end_date(start_date: str, duration_hours: int, time_str: str = "10:00 AM") -> str:
    """Compute an ISO end_date from start_date, start time, and event duration_hours."""
    end_dt = compute_end_datetime(start_date, time_str, duration_hours)
    if end_dt is not None:
        return end_dt.strftime("%Y-%m-%d")
    clean_start = (start_date or "").strip()[:10]
    if not clean_start:
        return ""
    try:
        start_dt = datetime.strptime(clean_start, "%Y-%m-%d")
        extra_days = max(0, int(duration_hours or 0) // 24)
        return (start_dt + timedelta(days=extra_days)).strftime("%Y-%m-%d")
    except Exception:
        return (start_date or "").strip()


def compute_realtime_event_status(
    start_date: str,
    time_str: str = "10:00 AM",
    duration_hours: int = 4,
    now: datetime = None,
    fallback_status: str = "Upcoming"
) -> str:
    """
    Determine real-time lifecycle status from local calendar date, clock time, and duration:
      - Completed: real-time now >= start_dt + duration_hours (previous date/month/year or elapsed today)
      - Ongoing:   start_dt <= now < start_dt + duration_hours (started and duration still active)
      - Upcoming:  now < start_dt
    """
    fb = (fallback_status or "Upcoming").strip().title()
    if fb == "Cancelled":
        return "Cancelled"
    start_dt = parse_event_datetime(start_date, time_str)
    end_dt = compute_end_datetime(start_date, time_str, duration_hours)
    if start_dt is None or end_dt is None:
        return fb if fb in ("Ongoing", "Upcoming", "Completed", "Cancelled") else "Upcoming"

    if now is None:
        ref_now = datetime.now()
    elif now.tzinfo is not None:
        ref_now = now.astimezone().replace(tzinfo=None)
    else:
        ref_now = now

    if ref_now >= end_dt:
        return "Completed"
    if ref_now >= start_dt:
        return "Ongoing"
    return "Upcoming"


def sync_all_event_statuses(cursor, conn=None, now: datetime = None, sync_firestore: bool = True) -> int:
    """Refresh stored event statuses and end_dates in SQLite using the current real-time clock."""
    cursor.execute("""
    SELECT event_id, date, start_date, end_date, time, duration_hours, event_duration, status
    FROM events
    """)
    rows = cursor.fetchall()
    changed = 0
    for r in rows:
        s_date = (r["start_date"] or r["date"] or "").strip()
        dur = int(r["event_duration"] or r["duration_hours"] or 4)
        t_str = r["time"] or "10:00 AM"
        live_status = compute_realtime_event_status(
            s_date, t_str, dur, now=now, fallback_status=r["status"] or "Upcoming"
        )
        computed_end = compute_end_date(s_date, dur, t_str)
        cur_status = (r["status"] or "").strip()
        cur_end = (r["end_date"] or "").strip()

        if cur_status != live_status or (not cur_end and computed_end):
            cursor.execute("""
            UPDATE events
            SET status = ?,
                end_date = COALESCE(NULLIF(end_date, ''), ?)
            WHERE event_id = ?
            """, (live_status, computed_end, r["event_id"]))
            changed += 1

    if changed > 0:
        if conn is not None:
            conn.commit()
        if sync_firestore:
            _fb_sync_query(cursor, "events", "event_id", "SELECT * FROM events")
    return changed


def sync_user_to_er_entity(cursor, user_row: dict, sync_firestore: bool = True):
    """Mirror a user record into its ER entity table (admins, staff, or students)."""
    if not user_row or not user_row.get("usn"):
        return

    usn = str(user_row["usn"]).strip()
    role = (user_row.get("role") or "student").strip().lower()
    name = (user_row.get("name") or usn).strip()
    email = (user_row.get("email") or "").strip().lower()
    password = user_row.get("password") or ""
    department = normalize_department_name(user_row.get("department") or "General")
    year = int(user_row.get("year") or 0)
    created_at = user_row.get("created_at") or datetime.now().isoformat()
    post = (user_row.get("post") or "").strip()
    dob = (user_row.get("dob") or "").strip()
    address = (user_row.get("address") or "").strip()

    if role == "admin":
        effective_post = post or ("Faculty Coordinator" if usn == "FACULTY01" else "System Administrator")
        cursor.execute(
            "UPDATE users SET post = ? WHERE usn = ? AND COALESCE(post, '') = ''",
            (effective_post, usn)
        )
        cursor.execute("""
        INSERT INTO admins (admin_id, name, password, post, email, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(admin_id) DO UPDATE SET
            name = excluded.name,
            password = CASE WHEN excluded.password != '' THEN excluded.password ELSE admins.password END,
            post = CASE WHEN excluded.post != '' THEN excluded.post ELSE admins.post END,
            email = excluded.email
        """, (usn, name, password, effective_post, email, created_at))
    elif role in ("faculty", "staff"):
        effective_post = post or f"Coordinator ({department or 'CSE'})"
        effective_addr = address or "KLS VDIT Campus, Haliyal"
        cursor.execute(
            "UPDATE users SET post = COALESCE(NULLIF(post, ''), ?), address = COALESCE(NULLIF(address, ''), ?) WHERE usn = ?",
            (effective_post, effective_addr, usn)
        )
        cursor.execute("""
        INSERT INTO staff (staff_id, name, post, address, email, department, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(staff_id) DO UPDATE SET
            name = excluded.name,
            post = CASE WHEN excluded.post != '' THEN excluded.post ELSE staff.post END,
            address = CASE WHEN excluded.address != '' THEN excluded.address ELSE staff.address END,
            email = excluded.email,
            department = excluded.department
        """, (usn, name, effective_post, effective_addr, email, department, created_at))
    elif role == "student":
        effective_addr = address or "KLS VDIT Campus, Haliyal"
        effective_year = year if year > 0 else 1
        cursor.execute(
            "UPDATE users SET address = COALESCE(NULLIF(address, ''), ?) WHERE usn = ?",
            (effective_addr, usn)
        )
        cursor.execute("""
        INSERT INTO students (usn, name, year, dob, address, email, department, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(usn) DO UPDATE SET
            name = excluded.name,
            year = excluded.year,
            dob = CASE WHEN excluded.dob != '' THEN excluded.dob ELSE students.dob END,
            address = CASE WHEN excluded.address != '' THEN excluded.address ELSE students.address END,
            email = excluded.email,
            department = excluded.department
        """, (usn, name, effective_year, dob, effective_addr, email, department, created_at))

    # Mirror ER user and role entity document into Cloud Firestore when configured
    if sync_firestore:
        _fb_sync_query(cursor, "users", "usn", "SELECT * FROM users WHERE usn = ?", (usn,))
        if role == "admin":
            _fb_sync_query(cursor, "admins", "admin_id", "SELECT * FROM admins WHERE admin_id = ?", (usn,))
        elif role in ("faculty", "staff"):
            _fb_sync_query(cursor, "staff", "staff_id", "SELECT * FROM staff WHERE staff_id = ?", (usn,))
        elif role == "student":
            _fb_sync_query(cursor, "students", "usn", "SELECT * FROM students WHERE usn = ?", (usn,))


def get_default_admin_id(cursor) -> str:
    """Return the primary Admin identifier in admins for fallback Created-by attribution."""
    cursor.execute("""
    SELECT admin_id FROM admins
    ORDER BY CASE admin_id WHEN 'ADMIN01' THEN 0 WHEN 'FACULTY01' THEN 1 ELSE 2 END, admin_id ASC
    LIMIT 1
    """)
    row = cursor.fetchone()
    return row["admin_id"] if row else "ADMIN01"


def resolve_created_by_admin_id(cursor, preferred_admin_id: str = None) -> str:
    """Resolve an admin_id that exists in admins for the Created-by FK."""
    if preferred_admin_id:
        candidate = str(preferred_admin_id).strip()
        cursor.execute("SELECT admin_id FROM admins WHERE admin_id = ?", (candidate,))
        row = cursor.fetchone()
        if row:
            return row["admin_id"]
    return get_default_admin_id(cursor)


def sync_event_er_relationships(
    cursor,
    event_id: str,
    start_date: str = None,
    end_date: str = None,
    duration_hours: int = None,
    admin_id: str = None,
    created_at: str = None,
    sync_firestore: bool = True,
):
    """Synchronize Event ER attributes (start_date, end_date, event_duration) and Created-by Admin link."""
    cursor.execute("SELECT date, time, duration_hours, start_date, end_date, event_duration, created_by_admin_id FROM events WHERE event_id = ?", (event_id,))
    evt = cursor.fetchone()
    if not evt:
        return

    s_date = (start_date or evt["start_date"] or evt["date"] or "").strip()
    dur = int(duration_hours if duration_hours is not None else (evt["event_duration"] or evt["duration_hours"] or 4))
    t_str = (evt["time"] or "10:00 AM").strip()
    e_date = (end_date or evt["end_date"] or compute_end_date(s_date, dur, t_str)).strip()
    resolved_admin = resolve_created_by_admin_id(cursor, admin_id or evt["created_by_admin_id"])

    cursor.execute("""
    UPDATE events
    SET start_date = ?,
        end_date = ?,
        event_duration = ?,
        created_by_admin_id = ?
    WHERE event_id = ?
    """, (s_date, e_date, dur, resolved_admin, event_id))

    ts = created_at or datetime.now().isoformat()
    cursor.execute("""
    INSERT INTO created_by (event_id, admin_id, created_at)
    VALUES (?, ?, ?)
    ON CONFLICT(event_id) DO UPDATE SET
        admin_id = excluded.admin_id
    """, (event_id, resolved_admin, ts))

    if sync_firestore:
        _fb_sync_query(cursor, "events", "event_id", "SELECT * FROM events WHERE event_id = ?", (event_id,))
        _fb_sync_query(cursor, "created_by", "event_id", "SELECT * FROM created_by WHERE event_id = ?", (event_id,))


def sync_registration_to_joined_by(cursor, reg_id: str, event_id: str, usn: str, joined_at: str = None, sync_firestore: bool = True):
    """Mirror a registration into the ER joined_by table linking Event to Student, Staff, or Admin."""
    cursor.execute(
        "SELECT usn, name, email, password, department, year, role, created_at, post, dob, address FROM users WHERE usn = ?",
        (usn,)
    )
    user_row = cursor.fetchone()
    role = (user_row["role"] if user_row else "student").strip().lower()
    if user_row:
        sync_user_to_er_entity(cursor, dict(user_row), sync_firestore=sync_firestore)

    student_usn = None
    staff_id = None
    admin_id = None
    if role == "admin":
        participant_type = "Admin"
        admin_id = usn
    elif role in ("faculty", "staff"):
        participant_type = "Staff"
        staff_id = usn
    elif role == "student":
        participant_type = "Student"
        student_usn = usn
    else:
        participant_type = "Participant"

    ts = joined_at or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute("""
    UPDATE registrations
    SET participant_type = ?,
        student_usn = ?,
        staff_id = ?,
        admin_id = ?
    WHERE reg_id = ?
    """, (participant_type, student_usn, staff_id, admin_id, reg_id))

    cursor.execute("""
    INSERT INTO joined_by (
        reg_id, event_id, participant_id, participant_type,
        student_usn, staff_id, admin_id, joined_at
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    ON CONFLICT(reg_id) DO UPDATE SET
        event_id = excluded.event_id,
        participant_id = excluded.participant_id,
        participant_type = excluded.participant_type,
        student_usn = excluded.student_usn,
        staff_id = excluded.staff_id,
        admin_id = excluded.admin_id,
        joined_at = excluded.joined_at
    """, (reg_id, event_id, usn, participant_type, student_usn, staff_id, admin_id, ts))

    if sync_firestore:
        _fb_sync_query(cursor, "registrations", "reg_id", "SELECT * FROM registrations WHERE reg_id = ?", (reg_id,))
        _fb_sync_query(cursor, "joined_by", "reg_id", "SELECT * FROM joined_by WHERE reg_id = ?", (reg_id,))


def backfill_er_model(cursor, conn):
    """Idempotently backfill existing users, events, and registrations into ER entity and relationship tables."""
    cursor.execute("SELECT usn, name, email, password, department, year, role, created_at, post, dob, address FROM users")
    for row in cursor.fetchall():
        sync_user_to_er_entity(cursor, dict(row), sync_firestore=False)

    cursor.execute("SELECT event_id, date, time, duration_hours, start_date, end_date, event_duration, created_by_admin_id FROM events")
    for evt in cursor.fetchall():
        dur = evt["duration_hours"] or evt["event_duration"] or 4
        s_date = evt["start_date"] or evt["date"]
        t_str = evt["time"] or "10:00 AM"
        e_date = evt["end_date"] if (evt["event_duration"] == evt["duration_hours"] and evt["end_date"]) else compute_end_date(s_date, dur, t_str)
        sync_event_er_relationships(
            cursor,
            evt["event_id"],
            start_date=s_date,
            end_date=e_date,
            duration_hours=dur,
            admin_id=evt["created_by_admin_id"],
            sync_firestore=False,
        )

    cursor.execute("SELECT reg_id, event_id, usn, registered_at FROM registrations")
    for reg in cursor.fetchall():
        sync_registration_to_joined_by(cursor, reg["reg_id"], reg["event_id"], reg["usn"], reg["registered_at"], sync_firestore=False)

    sync_all_event_statuses(cursor, conn, sync_firestore=False)
    conn.commit()

def init_db():
    conn = get_connection()
    cursor = conn.cursor()

    # 1. Users Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS users (
        usn TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        email TEXT NOT NULL,
        password TEXT DEFAULT 'pass123',
        department TEXT NOT NULL,
        year INTEGER NOT NULL,
        interests TEXT,
        role TEXT DEFAULT 'student',
        created_at TEXT,
        auth_provider TEXT DEFAULT 'email',
        uid TEXT,
        post TEXT DEFAULT '',
        dob TEXT DEFAULT '',
        address TEXT DEFAULT '',
        college TEXT DEFAULT ''
    )
    """)

    # Schema migration for existing DB
    for col_def in [
        ("password", "TEXT DEFAULT 'pass123'"),
        ("created_at", "TEXT"),
        ("auth_provider", "TEXT DEFAULT 'email'"),
        ("uid", "TEXT"),
        ("post", "TEXT DEFAULT ''"),
        ("dob", "TEXT DEFAULT ''"),
        ("address", "TEXT DEFAULT ''"),
        ("college", "TEXT DEFAULT ''"),
        ("email_opt_in", "INTEGER DEFAULT 1"),
        ("in_app_opt_in", "INTEGER DEFAULT 1"),
    ]:
        try:
            cursor.execute(f"ALTER TABLE users ADD COLUMN {col_def[0]} {col_def[1]}")
        except Exception:
            pass
    try:
        cursor.execute(
            "UPDATE users SET college = 'KLS VDIT, Haliyal' WHERE COALESCE(TRIM(college), '') = '' AND (LOWER(COALESCE(role, '')) IN ('student', 'faculty', 'staff', 'admin') OR LOWER(COALESCE(email, '')) LIKE '%@klsvdit.edu.in')"
        )
    except Exception:
        pass

    # ER Entity Tables (Admin, Staff, Student)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS admins (
        admin_id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        password TEXT NOT NULL,
        post TEXT NOT NULL DEFAULT 'System Administrator',
        email TEXT,
        created_at TEXT
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS staff (
        staff_id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        post TEXT NOT NULL DEFAULT 'Faculty Coordinator',
        address TEXT DEFAULT '',
        email TEXT,
        department TEXT,
        created_at TEXT
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS students (
        usn TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        year INTEGER NOT NULL DEFAULT 1,
        dob TEXT DEFAULT '',
        address TEXT DEFAULT '',
        email TEXT,
        department TEXT,
        created_at TEXT
    )
    """)

    # Users Fast Lookup Indexes
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_users_email ON users(email)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_users_role ON users(role)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_users_uid ON users(uid)")

    # Persistent Sessions Table (survives Uvicorn reload / restarts)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS sessions (
        token TEXT PRIMARY KEY,
        usn TEXT NOT NULL,
        role TEXT NOT NULL,
        created_at TEXT NOT NULL,
        last_used_at TEXT NOT NULL
    )
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_sessions_usn ON sessions(usn)")
    # Add last_used_at column if migrating from older schema
    cursor.execute("PRAGMA table_info(sessions)")
    columns = [row[1] for row in cursor.fetchall()]
    if "last_used_at" not in columns:
        cursor.execute("ALTER TABLE sessions ADD COLUMN last_used_at TEXT NOT NULL DEFAULT ''")
        cursor.execute("UPDATE sessions SET last_used_at = created_at WHERE last_used_at = ''")

    # Persistent App Settings Table (stores generated HMAC secret, etc.)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS app_settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    )
    """)

    # Google Sign-In Verification Challenges (6-digit OTP hashes + TTL + rate limit)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS google_verifications (
        challenge_id TEXT PRIMARY KEY,
        email TEXT NOT NULL,
        role TEXT NOT NULL,
        code_hash TEXT NOT NULL,
        attempts INTEGER DEFAULT 0,
        max_attempts INTEGER DEFAULT 5,
        verified INTEGER DEFAULT 0,
        created_at TEXT NOT NULL,
        expires_at TEXT NOT NULL
    )
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_goog_verify_email ON google_verifications(email)")

    # Lock any legacy static placeholder passwords so they cannot be used via password login
    try:
        cursor.execute("UPDATE users SET password = '!google_oauth_no_password' WHERE password = 'google_oauth_verified'")
    except Exception:
        pass

    # 2. Events Table (ER Entity: Event -> event_id, start_date, end_date, event_duration, created_by_admin_id)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS events (
        event_id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        category TEXT NOT NULL,
        department TEXT NOT NULL,
        venue TEXT NOT NULL,
        venue_capacity INTEGER NOT NULL,
        date TEXT NOT NULL,
        time TEXT NOT NULL,
        day_of_week TEXT,
        duration_hours INTEGER NOT NULL,
        fee REAL DEFAULT 0,
        base_price REAL DEFAULT 0,
        pricing_model TEXT DEFAULT 'FIXED',
        speaker_tier TEXT,
        tags TEXT,
        status TEXT DEFAULT 'Upcoming',
        registered_count INTEGER DEFAULT 0,
        actual_turnout INTEGER DEFAULT 0,
        description TEXT,
        start_date TEXT,
        end_date TEXT,
        event_duration INTEGER DEFAULT 4,
        min_tickets_per_user INTEGER DEFAULT 1,
        max_tickets_per_user INTEGER DEFAULT 20,
        created_by_admin_id TEXT REFERENCES admins(admin_id),
        version INTEGER DEFAULT 1
    )
    """)

    for col_def in [
        ("base_price", "REAL DEFAULT 0"),
        ("pricing_model", "TEXT DEFAULT 'FIXED'"),
        ("start_date", "TEXT"),
        ("end_date", "TEXT"),
        ("event_duration", "INTEGER DEFAULT 4"),
        ("min_tickets_per_user", "INTEGER DEFAULT 1"),
        ("max_tickets_per_user", "INTEGER DEFAULT 20"),
        ("created_by_admin_id", "TEXT REFERENCES admins(admin_id)"),
        ("created_by_usn", "TEXT DEFAULT ''"),
        ("version", "INTEGER DEFAULT 1")
    ]:
        try:
            cursor.execute(f"ALTER TABLE events ADD COLUMN {col_def[0]} {col_def[1]}")
        except Exception:
            pass

    # Ensure base_price mirrors fee, ticket limits are normalized, and remove legacy dynamic pricing_rules table
    try:
        cursor.execute("UPDATE events SET base_price = fee WHERE base_price = 0 AND fee > 0")
        cursor.execute("UPDATE events SET pricing_model = 'FIXED' WHERE COALESCE(pricing_model, '') = '' OR pricing_model = 'DYNAMIC_TIER'")
        cursor.execute("UPDATE events SET min_tickets_per_user = 1 WHERE COALESCE(min_tickets_per_user, 0) < 1")
        cursor.execute("UPDATE events SET max_tickets_per_user = 20 WHERE COALESCE(max_tickets_per_user, 0) < 1")
    except Exception:
        pass
    cursor.execute("DROP TABLE IF EXISTS pricing_rules")

    # 4. UPI Orders Table (Dynamic QR Code & Gateway Handshake)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS upi_orders (
        order_id TEXT PRIMARY KEY,
        event_id TEXT NOT NULL,
        usn TEXT NOT NULL,
        ticket_type TEXT NOT NULL,
        quantity INTEGER DEFAULT 1,
        unit_price REAL NOT NULL,
        subtotal REAL NOT NULL,
        discount_amount REAL DEFAULT 0.0,
        total_amount REAL NOT NULL,
        currency TEXT DEFAULT 'INR',
        upi_intent_uri TEXT NOT NULL,
        qr_data_uri TEXT NOT NULL,
        gateway TEXT DEFAULT 'Razorpay/PhonePe',
        payment_status TEXT DEFAULT 'PENDING',
        utr_number TEXT,
        id_doc_id TEXT,
        id_doc_type TEXT,
        college TEXT DEFAULT '',
        created_at TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        completed_at TEXT,
        FOREIGN KEY(event_id) REFERENCES events(event_id),
        FOREIGN KEY(usn) REFERENCES users(usn)
    )
    """)

    for col_def in [
        ("id_doc_id", "TEXT"),
        ("id_doc_type", "TEXT"),
        ("college", "TEXT DEFAULT ''"),
        ("member_doc_ids_json", "TEXT DEFAULT '[]'")
    ]:
        try:
            cursor.execute(f"ALTER TABLE upi_orders ADD COLUMN {col_def[0]} {col_def[1]}")
        except Exception:
            pass

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_upi_orders_event ON upi_orders(event_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_upi_orders_usn ON upi_orders(usn)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_upi_orders_status ON upi_orders(payment_status)")

    # 5. Payments History Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS payments (
        payment_id TEXT PRIMARY KEY,
        reg_id TEXT,
        event_id TEXT NOT NULL,
        usn TEXT NOT NULL,
        upi_id TEXT NOT NULL,
        upi_ref_id TEXT NOT NULL,
        base_amount REAL NOT NULL,
        discount_amount REAL DEFAULT 0.0,
        final_amount REAL NOT NULL,
        pricing_model_applied TEXT NOT NULL,
        pricing_breakdown_json TEXT NOT NULL,
        payment_status TEXT DEFAULT 'Success',
        payment_gateway TEXT DEFAULT 'UPI',
        payment_timestamp TEXT NOT NULL,
        razorpay_order_id TEXT DEFAULT '',
        razorpay_payment_id TEXT DEFAULT '',
        payment_method TEXT DEFAULT '',
        refund_id TEXT DEFAULT '',
        refund_status TEXT DEFAULT 'None',
        refund_amount REAL DEFAULT 0.0,
        FOREIGN KEY(event_id) REFERENCES events(event_id),
        FOREIGN KEY(usn) REFERENCES users(usn)
    )
    """)

    for col_def in [
        ("razorpay_order_id", "TEXT DEFAULT ''"),
        ("razorpay_payment_id", "TEXT DEFAULT ''"),
        ("payment_method", "TEXT DEFAULT ''"),
        ("refund_id", "TEXT DEFAULT ''"),
        ("refund_status", "TEXT DEFAULT 'None'"),
        ("refund_amount", "REAL DEFAULT 0.0"),
    ]:
        try:
            cursor.execute(f"ALTER TABLE payments ADD COLUMN {col_def[0]} {col_def[1]}")
        except Exception:
            pass

    # 5b. Razorpay Payment Orders & Transactions Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS payment_orders (
        internal_order_id TEXT PRIMARY KEY,
        razorpay_order_id TEXT UNIQUE,
        razorpay_payment_id TEXT DEFAULT '',
        razorpay_signature TEXT DEFAULT '',
        usn TEXT NOT NULL,
        event_id TEXT NOT NULL,
        primary_ticket_id TEXT DEFAULT '',
        ticket_ids_json TEXT DEFAULT '[]',
        ticket_type TEXT NOT NULL DEFAULT 'Standard',
        quantity INTEGER NOT NULL DEFAULT 1,
        unit_price REAL NOT NULL DEFAULT 0.0,
        amount_paise INTEGER NOT NULL DEFAULT 0,
        payment_amount REAL NOT NULL DEFAULT 0.0,
        currency TEXT NOT NULL DEFAULT 'INR',
        payment_method TEXT DEFAULT '',
        payment_status TEXT NOT NULL DEFAULT 'Pending',
        gateway_mode TEXT NOT NULL DEFAULT 'test',
        receipt TEXT DEFAULT '',
        id_doc_id TEXT,
        id_doc_type TEXT,
        college TEXT DEFAULT '',
        member_doc_ids_json TEXT DEFAULT '[]',
        fulfilled INTEGER NOT NULL DEFAULT 0,
        refund_status TEXT NOT NULL DEFAULT 'None',
        refund_id TEXT DEFAULT '',
        refund_amount REAL DEFAULT 0.0,
        refunded_at TEXT DEFAULT '',
        failure_reason TEXT DEFAULT '',
        notes_json TEXT DEFAULT '{}',
        created_at TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        completed_at TEXT DEFAULT '',
        updated_at TEXT NOT NULL
    )
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_payment_orders_rzp_oid ON payment_orders(razorpay_order_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_payment_orders_rzp_pid ON payment_orders(razorpay_payment_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_payment_orders_usn ON payment_orders(usn)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_payment_orders_event ON payment_orders(event_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_payment_orders_status ON payment_orders(payment_status)")

    # 5c. Razorpay Webhook Idempotency Log
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS razorpay_webhook_events (
        event_key TEXT PRIMARY KEY,
        event_type TEXT NOT NULL,
        razorpay_order_id TEXT DEFAULT '',
        razorpay_payment_id TEXT DEFAULT '',
        payload_hash TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'processed',
        received_at TEXT NOT NULL
    )
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_rzp_webhook_oid ON razorpay_webhook_events(razorpay_order_id)")

    # 6. Registrations Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS registrations (
        reg_id TEXT PRIMARY KEY,
        event_id TEXT NOT NULL,
        usn TEXT NOT NULL,
        registered_at TEXT NOT NULL,
        qr_token TEXT NOT NULL,
        attended INTEGER DEFAULT 0,
        attended_at TEXT,
        payment_status TEXT DEFAULT 'Free',
        amount_paid REAL DEFAULT 0.0,
        participant_type TEXT DEFAULT 'Student',
        student_usn TEXT,
        staff_id TEXT,
        admin_id TEXT,
        id_doc_id TEXT,
        id_doc_type TEXT,
        college TEXT DEFAULT '',
        order_id TEXT DEFAULT '',
        razorpay_order_id TEXT DEFAULT '',
        razorpay_payment_id TEXT DEFAULT '',
        payment_method TEXT DEFAULT '',
        FOREIGN KEY(event_id) REFERENCES events(event_id),
        FOREIGN KEY(usn) REFERENCES users(usn)
    )
    """)

    for col_def in [
        ("participant_type", "TEXT DEFAULT 'Student'"),
        ("student_usn", "TEXT"),
        ("staff_id", "TEXT"),
        ("admin_id", "TEXT"),
        ("id_doc_id", "TEXT"),
        ("id_doc_type", "TEXT"),
        ("college", "TEXT DEFAULT ''"),
        ("order_id", "TEXT DEFAULT ''"),
        ("razorpay_order_id", "TEXT DEFAULT ''"),
        ("razorpay_payment_id", "TEXT DEFAULT ''"),
        ("payment_method", "TEXT DEFAULT ''"),
    ]:
        try:
            cursor.execute(f"ALTER TABLE registrations ADD COLUMN {col_def[0]} {col_def[1]}")
        except Exception:
            pass
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_registrations_order_id ON registrations(order_id)")

    # ER Relationship Table: Created by (Event -> Admin)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS created_by (
        event_id TEXT PRIMARY KEY,
        admin_id TEXT NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY(event_id) REFERENCES events(event_id) ON DELETE CASCADE,
        FOREIGN KEY(admin_id) REFERENCES admins(admin_id) ON DELETE CASCADE
    )
    """)

    # ER Relationship Table: Joined by (Event -> Student, Admin, Staff)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS joined_by (
        reg_id TEXT PRIMARY KEY,
        event_id TEXT NOT NULL,
        participant_id TEXT NOT NULL,
        participant_type TEXT NOT NULL,
        student_usn TEXT,
        staff_id TEXT,
        admin_id TEXT,
        joined_at TEXT NOT NULL,
        FOREIGN KEY(event_id) REFERENCES events(event_id) ON DELETE CASCADE,
        FOREIGN KEY(student_usn) REFERENCES students(usn) ON DELETE CASCADE,
        FOREIGN KEY(staff_id) REFERENCES staff(staff_id) ON DELETE CASCADE,
        FOREIGN KEY(admin_id) REFERENCES admins(admin_id) ON DELETE CASCADE
    )
    """)

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_events_created_by_admin ON events(created_by_admin_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_joined_by_event ON joined_by(event_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_joined_by_type ON joined_by(participant_type)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_joined_by_student ON joined_by(student_usn)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_joined_by_staff ON joined_by(staff_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_joined_by_admin ON joined_by(admin_id)")

    # 4. Notifications & Real-Time Broadcast Messages
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS broadcast_messages (
        message_id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        content TEXT NOT NULL,
        sender_id TEXT NOT NULL,
        sender_name TEXT DEFAULT '',
        sender_role TEXT NOT NULL,
        target_audience TEXT NOT NULL,
        event_id TEXT DEFAULT '',
        target_department TEXT DEFAULT 'All',
        target_user_ids_json TEXT DEFAULT '[]',
        delivery_channel TEXT NOT NULL DEFAULT 'both',
        scheduled_at TEXT DEFAULT '',
        created_at TEXT NOT NULL,
        sent_at TEXT DEFAULT '',
        status TEXT NOT NULL DEFAULT 'sent',
        recipients_count INTEGER DEFAULT 0,
        in_app_count INTEGER DEFAULT 0,
        email_sent_count INTEGER DEFAULT 0,
        email_failed_count INTEGER DEFAULT 0,
        archived_at TEXT DEFAULT ''
    )
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_broadcast_status ON broadcast_messages(status)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_broadcast_event ON broadcast_messages(event_id)")

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS notifications (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        notification_id TEXT DEFAULT '',
        message_id TEXT DEFAULT '',
        usn TEXT NOT NULL,
        sender_id TEXT DEFAULT '',
        sender_name TEXT DEFAULT '',
        sender_role TEXT DEFAULT '',
        event_id TEXT DEFAULT '',
        title TEXT NOT NULL,
        message TEXT NOT NULL,
        type TEXT DEFAULT 'info',
        is_read INTEGER DEFAULT 0,
        created_at TEXT NOT NULL,
        read_at TEXT DEFAULT ''
    )
    """)
    for col_def in [
        ("notification_id", "TEXT DEFAULT ''"),
        ("message_id", "TEXT DEFAULT ''"),
        ("sender_id", "TEXT DEFAULT ''"),
        ("sender_name", "TEXT DEFAULT ''"),
        ("sender_role", "TEXT DEFAULT ''"),
        ("event_id", "TEXT DEFAULT ''"),
        ("read_at", "TEXT DEFAULT ''"),
    ]:
        try:
            cursor.execute(f"ALTER TABLE notifications ADD COLUMN {col_def[0]} {col_def[1]}")
        except Exception:
            pass
    try:
        cursor.execute("UPDATE notifications SET notification_id = 'NOTIF-' || id WHERE COALESCE(notification_id, '') = ''")
    except Exception:
        pass
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_notif_usn ON notifications(usn)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_notif_msg ON notifications(message_id)")

    # 5. Feedback Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS feedback (
        feedback_id TEXT PRIMARY KEY,
        event_id TEXT NOT NULL,
        usn TEXT NOT NULL,
        rating INTEGER NOT NULL,
        review_text TEXT NOT NULL,
        sentiment TEXT,
        polarity REAL,
        aspect TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY(event_id) REFERENCES events(event_id),
        FOREIGN KEY(usn) REFERENCES users(usn)
    )
    """)

    # 6. System Usability Scale (SUS) Evaluations
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS sus_evaluations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        usn TEXT NOT NULL,
        q1 INTEGER, q2 INTEGER, q3 INTEGER, q4 INTEGER, q5 INTEGER,
        q6 INTEGER, q7 INTEGER, q8 INTEGER, q9 INTEGER, q10 INTEGER,
        sus_score REAL NOT NULL,
        created_at TEXT NOT NULL
    )
    """)

    # 7. Registration Slot Windows (5-min user booking window + student/participant pacing)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS registration_slots (
        slot_id TEXT PRIMARY KEY,
        event_id TEXT NOT NULL,
        usn TEXT NOT NULL,
        role TEXT NOT NULL,
        queue_delay_seconds INTEGER DEFAULT 0,
        window_seconds INTEGER DEFAULT 300,
        created_at TEXT NOT NULL,
        ready_at TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        consumed INTEGER DEFAULT 0,
        FOREIGN KEY(event_id) REFERENCES events(event_id) ON DELETE CASCADE,
        FOREIGN KEY(usn) REFERENCES users(usn) ON DELETE CASCADE
    )
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_reg_slots_user_event ON registration_slots(usn, event_id)")

    # 8. Uploaded ID Verification Documents (Student College ID / Participant Govt or College ID)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS id_documents (
        doc_id TEXT PRIMARY KEY,
        usn TEXT NOT NULL,
        role TEXT NOT NULL,
        doc_type TEXT NOT NULL,
        original_filename TEXT NOT NULL,
        mime_type TEXT NOT NULL,
        file_path TEXT NOT NULL,
        file_size INTEGER NOT NULL,
        uploaded_at TEXT NOT NULL,
        FOREIGN KEY(usn) REFERENCES users(usn) ON DELETE CASCADE
    )
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_id_docs_user ON id_documents(usn)")

    # 9. Outbound Email Audit Log Table (Confirmation & Broadcast Alerts)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS email_logs (
        log_id TEXT PRIMARY KEY,
        recipient_email TEXT NOT NULL,
        usn TEXT,
        event_id TEXT,
        email_type TEXT NOT NULL,
        subject TEXT NOT NULL,
        body TEXT NOT NULL,
        delivery_mode TEXT NOT NULL,
        status TEXT DEFAULT 'sent',
        error_detail TEXT DEFAULT '',
        created_at TEXT NOT NULL,
        dedup_key TEXT DEFAULT '',
        provider TEXT DEFAULT '',
        provider_message_id TEXT DEFAULT '',
        retry_count INTEGER DEFAULT 0,
        next_retry_at TEXT DEFAULT '',
        html_body TEXT DEFAULT ''
    )
    """)
    for col_def in [
        ("dedup_key", "TEXT DEFAULT ''"),
        ("provider", "TEXT DEFAULT ''"),
        ("provider_message_id", "TEXT DEFAULT ''"),
        ("retry_count", "INTEGER DEFAULT 0"),
        ("next_retry_at", "TEXT DEFAULT ''"),
        ("html_body", "TEXT DEFAULT ''"),
    ]:
        try:
            cursor.execute(f"ALTER TABLE email_logs ADD COLUMN {col_def[0]} {col_def[1]}")
        except Exception:
            pass
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_email_logs_usn ON email_logs(usn)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_email_logs_event ON email_logs(event_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_email_logs_type ON email_logs(email_type)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_email_logs_dedup ON email_logs(dedup_key)")

    # 10. Password Reset Challenges Table (Forgot Password)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS password_resets (
        reset_id TEXT PRIMARY KEY,
        usn TEXT NOT NULL,
        email TEXT NOT NULL,
        code_hash TEXT NOT NULL,
        attempts INTEGER DEFAULT 0,
        max_attempts INTEGER DEFAULT 5,
        used INTEGER DEFAULT 0,
        created_at TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        FOREIGN KEY (usn) REFERENCES users (usn) ON DELETE CASCADE
    )
    """)

    # Remove deprecated waitlist table if present
    cursor.execute("DROP TABLE IF EXISTS event_waitlist")

    conn.commit()

    # Seed initial data if tables are empty
    seed_data(cursor, conn)

    # Upgrade any legacy plaintext passwords in users/admins to bcrypt hashes (leaving OAuth sentinels untouched)
    cursor.execute("SELECT usn, password FROM users")
    for pw_row in cursor.fetchall():
        raw_pw = (pw_row["password"] or "").strip()
        if raw_pw and not raw_pw.startswith(("$2a$", "$2b$", "$2y$", "!google_oauth")) and raw_pw != "google_oauth_verified":
            hashed_pw = bcrypt.hashpw(raw_pw.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
            cursor.execute("UPDATE users SET password = ? WHERE usn = ?", (hashed_pw, pw_row["usn"]))
    conn.commit()

    # Normalize any legacy 'Faculty CSE' labels to 'CSE'
    cursor.execute("UPDATE users SET department = 'CSE' WHERE LOWER(TRIM(COALESCE(department, ''))) IN ('faculty cse', 'cse faculty')")
    cursor.execute("UPDATE staff SET department = 'CSE', post = REPLACE(COALESCE(post, ''), 'Faculty CSE', 'CSE') WHERE LOWER(TRIM(COALESCE(department, ''))) IN ('faculty cse', 'cse faculty') OR COALESCE(post, '') LIKE '%Faculty CSE%'")

    # Ensure completed campus events contain attended student records across all departments (idempotent migration)
    cursor.execute("SELECT value FROM app_settings WHERE key = 'seed_all_dept_attended_v1'")
    if not cursor.fetchone():
        dept_event_targets = [
            ("CSE", ["EVT-004", "EVT-002"]),
            ("ECE", ["EVT-007", "EVT-002"]),
            ("MECH", ["EVT-011", "EVT-002"]),
            ("CIVIL", ["EVT-012", "EVT-002"]),
        ]
        now_seed_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        for dept_name, evt_candidates in dept_event_targets:
            cursor.execute(
                "SELECT usn, department, college FROM users WHERE LOWER(COALESCE(role, '')) = 'student' AND department = ? ORDER BY usn ASC LIMIT 3",
                (dept_name,),
            )
            dept_students = cursor.fetchall()
            for stu_row in dept_students:
                stu_usn = stu_row["usn"]
                stu_college = resolve_user_college(stu_row["college"], role="student", department=dept_name)
                for target_eid in evt_candidates:
                    cursor.execute("SELECT 1 FROM events WHERE event_id = ?", (target_eid,))
                    if not cursor.fetchone():
                        continue
                    cursor.execute(
                        "SELECT 1 FROM registrations WHERE event_id = ? AND UPPER(usn) = UPPER(?)",
                        (target_eid, stu_usn),
                    )
                    if cursor.fetchone():
                        continue
                    cur_reg_id = next_sequential_id(cursor, "registrations", "reg_id", "REG-", 4)
                    qr_tok = f"TICKET:{target_eid}:{stu_usn}:{cur_reg_id}:SEED_{secrets.token_hex(4).upper()}"
                    cursor.execute("""
                    INSERT INTO registrations (
                        reg_id, event_id, usn, registered_at, qr_token, attended, attended_at,
                        payment_status, amount_paid, participant_type, student_usn, college
                    ) VALUES (?, ?, ?, ?, ?, 1, ?, 'Success', 0.0, 'Student', ?, ?)
                    """, (cur_reg_id, target_eid, stu_usn, now_seed_str, qr_tok, now_seed_str, stu_usn, stu_college))
        cursor.execute(
            "INSERT OR REPLACE INTO app_settings (key, value) VALUES ('seed_all_dept_attended_v1', 'done')"
        )
        conn.commit()

    # Sync all seeded/existing users, events, and registrations into ER entity/relationship tables
    backfill_er_model(cursor, conn)
    conn.close()

    if os.environ.get("FIREBASE_AUTO_SYNC_ON_STARTUP", "true").strip().lower() not in ("0", "false", "no"):
        _fb_trigger_async_backfill(get_connection)

def _bcrypt_hash_password(raw_password: str) -> str:
    return bcrypt.hashpw(raw_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def seed_data(cursor, conn):
    # Seed Predetermined Admin Account (faculty@klsvdit.edu.in) without clobbering existing password hashes
    cursor.execute("SELECT usn, password FROM users WHERE usn = 'FACULTY01'")
    fac_row = cursor.fetchone()
    if not fac_row:
        cursor.execute("""
        INSERT INTO users (usn, name, email, password, department, year, interests, role, created_at, auth_provider, uid)
        VALUES ('FACULTY01', 'Faculty Coordinator', 'faculty@klsvdit.edu.in', ?, 'CSE', 0, 'Administration;Teaching;Research;Symposium', 'admin', datetime('now'), 'google', 'FACULTY01')
        """, (_bcrypt_hash_password("admin@01"),))
    else:
        existing_pw = (fac_row["password"] or "").strip()
        new_pw = existing_pw if existing_pw.startswith(("$2a$", "$2b$", "$2y$")) else _bcrypt_hash_password(existing_pw or "admin@01")
        cursor.execute("""
        UPDATE users
        SET name = 'Faculty Coordinator',
            email = 'faculty@klsvdit.edu.in',
            password = ?,
            role = 'admin',
            auth_provider = 'google',
            uid = COALESCE(NULLIF(uid, ''), 'FACULTY01')
        WHERE usn = 'FACULTY01'
        """, (new_pw,))

    # Seed Predetermined Student Account (2vd24ci059@klsvdit.edu.in) without clobbering existing password hashes
    cursor.execute("SELECT usn, password FROM users WHERE usn = '2VD24CI059'")
    stu_row = cursor.fetchone()
    if not stu_row:
        cursor.execute("""
        INSERT INTO users (usn, name, email, password, department, year, interests, role, created_at, auth_provider, uid)
        VALUES ('2VD24CI059', 'Student User A', '2vd24ci059@klsvdit.edu.in', ?, 'AI & ML', 3, 'Deep Learning;Neural Networks;Python;Web Dev', 'student', datetime('now'), 'google', '2VD24CI059')
        """, (_bcrypt_hash_password("vedak2547"),))
    else:
        existing_pw = (stu_row["password"] or "").strip()
        new_pw = existing_pw if existing_pw.startswith(("$2a$", "$2b$", "$2y$")) else _bcrypt_hash_password(existing_pw or "vedak2547")
        cursor.execute("""
        UPDATE users
        SET email = '2vd24ci059@klsvdit.edu.in',
            password = ?,
            role = 'student',
            auth_provider = 'google',
            uid = COALESCE(NULLIF(uid, ''), '2VD24CI059')
        WHERE usn = '2VD24CI059'
        """, (new_pw,))

    # Seed Events from CSV
    cursor.execute("SELECT COUNT(*) FROM events")
    if cursor.fetchone()[0] == 0:
        events_csv = os.path.join(DATASET_DIR, "events_dataset.csv")
        if os.path.exists(events_csv):
            with open(events_csv, "r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    cursor.execute("""
                    INSERT OR IGNORE INTO events (
                        event_id, title, category, department, venue, venue_capacity,
                        date, time, day_of_week, duration_hours, fee, speaker_tier,
                        tags, status, registered_count, actual_turnout, description
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        row["event_id"], row["title"], row["category"], row["department"],
                        row["venue"], int(row["venue_capacity"]), row["date"], row["time"],
                        row["day_of_week"], int(row["duration_hours"]), float(row["fee"]),
                        row["speaker_tier"], row["tags"], row["status"],
                        int(row["registered_count"]), int(row["actual_turnout"]), row["description"]
                    ))
            print("[DB] Seeded events from dataset.")

    # Seed initial registrations and feedback for Completed events
    cursor.execute("SELECT COUNT(*) FROM registrations")
    if cursor.fetchone()[0] == 0:
        # Register sample student accounts into events
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        sample_students = ["2VD24CI059", "2VD24CI012", "2VD24CI043", "2VD24CI052"]
        sample_events = ["EVT-001", "EVT-002", "EVT-003", "EVT-007", "EVT-010"]
        
        reg_counter = 1
        for evt_id in sample_events:
            for usn in sample_students:
                reg_id = f"REG-{str(reg_counter).zfill(4)}"
                qr_token = f"TICKET:{evt_id}:{usn}:{reg_id}:SECURE_{abs(hash(reg_id))%10000}"
                cursor.execute("""
                INSERT INTO registrations (reg_id, event_id, usn, registered_at, qr_token, attended, attended_at, payment_status, amount_paid)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'Success', 0.0)
                """, (reg_id, evt_id, usn, now_str, qr_token, 1 if evt_id in ["EVT-001", "EVT-002"] else 0, now_str if evt_id in ["EVT-001", "EVT-002"] else None))
                reg_counter += 1

        # Seed initial feedback from dataset for Completed events
        feedback_csv = os.path.join(DATASET_DIR, "student_feedback_dataset.csv")
        if os.path.exists(feedback_csv):
            with open(feedback_csv, "r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                count = 0
                for row in reader:
                    if count >= 60:
                        break
                    cursor.execute("""
                    INSERT OR IGNORE INTO feedback (feedback_id, event_id, usn, rating, review_text, sentiment, polarity, aspect, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        row["feedback_id"], row["event_id"],
                        random_choice_usn(sample_students),
                        int(row["rating"]), row["review_text"],
                        row["sentiment"], 0.85 if row["sentiment"]=="Positive" else (0.5 if row["sentiment"]=="Neutral" else 0.2),
                        row["aspect"], now_str
                    ))
                    count += 1
            print("[DB] Seeded initial registrations & feedback.")

    conn.commit()

def get_user_by_identifier(identifier: str):
    """
    Look up user credentials and profile by email or USN (case-insensitive).
    Returns user dict if exists, None otherwise.
    """
    if not identifier:
        return None
    ident = identifier.strip().lower()
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
    SELECT usn, name, email, password, department, year, interests, role, created_at, auth_provider, uid, post, dob, address
    FROM users
    WHERE LOWER(usn) = ? OR LOWER(email) = ?
    """, (ident, ident))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None

def check_user_exists(identifier: str) -> bool:
    """Check whether a user with given USN or email already exists in the database."""
    return get_user_by_identifier(identifier) is not None

def save_db_session(token: str, usn: str, role: str, created_at: str = None, last_used_at: str = None):
    """Persist an authenticated session token in SQLite."""
    conn = get_connection()
    cursor = conn.cursor()
    now = datetime.now().isoformat()
    created = created_at or now
    last_used = last_used_at or now
    cursor.execute("""
    INSERT OR REPLACE INTO sessions (token, usn, role, created_at, last_used_at)
    VALUES (?, ?, ?, ?, ?)
    """, (token, usn, role, created, last_used))
    conn.commit()
    conn.close()

def get_db_session(token: str):
    """Retrieve a user record from a persisted session token."""
    if not token:
        return None
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
    SELECT u.*, s.created_at as session_created_at, s.last_used_at as session_last_used_at
    FROM sessions s
    JOIN users u ON s.usn = u.usn
    WHERE s.token = ?
    """, (token,))
    row = cursor.fetchone()
    conn.close()
    if row:
        user_dict = dict(row)
        user_dict.pop("password", None)
        return user_dict
    return None

def delete_db_session(token: str):
    """Delete a persisted session token upon logout."""
    if not token:
        return
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM sessions WHERE token = ?", (token,))
    conn.commit()
    conn.close()

def get_or_create_auth_secret() -> str:
    """Return a persistent server-side HMAC secret stored in SQLite app_settings."""
    env_secret = os.environ.get("AUTH_SECRET_KEY", "").strip()
    if env_secret:
        return env_secret
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT value FROM app_settings WHERE key = 'auth_hmac_secret'")
    row = cursor.fetchone()
    if row and row["value"]:
        conn.close()
        return row["value"]
    secret = secrets.token_hex(32)
    cursor.execute(
        "INSERT OR IGNORE INTO app_settings (key, value) VALUES ('auth_hmac_secret', ?)",
        (secret,)
    )
    conn.commit()
    cursor.execute("SELECT value FROM app_settings WHERE key = 'auth_hmac_secret'")
    saved = cursor.fetchone()
    conn.close()
    return saved["value"] if saved else secret

def next_sequential_id(cursor, table: str, column: str, prefix: str, pad: int = 4) -> str:
    """Generate a collision-free prefixed sequential ID even after deletions."""
    cursor.execute(f"SELECT COUNT(*) FROM {table}")
    num = cursor.fetchone()[0] + 1
    while True:
        candidate = f"{prefix}{str(num).zfill(pad)}"
        cursor.execute(f"SELECT 1 FROM {table} WHERE {column} = ?", (candidate,))
        if not cursor.fetchone():
            return candidate
        num += 1

def random_choice_usn(usn_list):
    import random
    return random.choice(usn_list)

if __name__ == "__main__":
    init_db()
    print("Database initialized successfully at:", DB_PATH)
