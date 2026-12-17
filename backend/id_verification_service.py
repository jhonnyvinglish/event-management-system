"""
ID Document Image Verification Service
KLS VDIT Campus Events Management System

Verifies that uploaded ID images are legible College ID Cards or Government IDs
(Aadhaar, PAN, Voter ID, Driving License, Passport) before storing them, rejecting
unrelated images (landscapes, selfies, blank screenshots, receipts, tiny icons, or
mismatched document types).
"""

from __future__ import annotations

import io
import os
import re
import subprocess
import tempfile
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
WINRT_OCR_SCRIPT = os.path.join(BASE_DIR, "winrt_ocr.ps1")

MIN_ID_WIDTH = 200
MIN_ID_HEIGHT = 120
MIN_LUMA_STD = 6.0

# Keywords & regexes used for document classification
_AADHAAR_KEYWORDS = (
    "aadhaar",
    "aadhar",
    "uidai",
    "unique identification",
    "mera aadhaar",
    "enrolment",
    "enrollment",
)
_AADHAAR_NUM_RE = re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b")
_AADHAAR_MASKED_RE = re.compile(r"\b[xX*]{4}[\s-]?[xX*]{4}[\s-]?\d{4}\b")

_PAN_KEYWORDS = (
    "income tax department",
    "permanent account number",
    "income tax",
)
_PAN_NUM_RE = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")

_DL_KEYWORDS = (
    "driving licen",
    "driver licen",
    "motor vehicle",
    "union of india",
    "transport",
    "dl no",
    "licence no",
    "license no",
)
_DL_NUM_RE = re.compile(r"\b[A-Z]{2}[-\s]?\d{2}[-\s]?(?:19|20)?\d{6,11}\b")

_VOTER_KEYWORDS = (
    "election commission",
    "elector",
    "voter",
    "epic",
)
_VOTER_NUM_RE = re.compile(r"\b[A-Z]{3}\d{7}\b")

_PASSPORT_KEYWORDS = (
    "passport",
    "republic of india",
    "place of birth",
    "date of expiry",
    "nationality",
)
_PASSPORT_MRZ_RE = re.compile(r"p<[a-z]{3}", re.IGNORECASE)

_GOVT_GENERIC_KEYWORDS = (
    "government of",
    "govt of",
    "govt.",
    "republic of india",
    "ministry of",
    "state of",
    "national identity",
    "unique identification",
)

_COLLEGE_KEYWORDS = (
    "college",
    "university",
    "institute",
    "vdit",
    "kls",
    "vidya",
    "technology",
    "engineering",
    "polytechnic",
    "academy",
    "campus",
    "school",
    "student",
    "identity card",
    "id card",
    "library card",
    "principal",
    "dean",
    "academic",
    "semester",
    "branch",
    "department",
    "dept",
    "usn",
    "roll no",
    "reg no",
    "registration",
    "admission",
    "b.e",
    "b.tech",
    "m.tech",
    "bca",
    "mca",
    "cse",
    "ai & ml",
    "aiml",
    "valid upto",
    "valid till",
)
# Allow common OCR lookalikes (I <-> 1, O <-> 0) inside USN tokens like 2VD24CI001 / 2VD24C1001
_USN_RE = re.compile(r"\b[1-4][A-Z]{2}\d{2}[A-Z0-9]{2,4}\d{2,4}\b")
_STUDENT_ID_RE = re.compile(r"\b(?:usn|roll|reg(?:istration)?|student\s*id|id)\s*(?:no)?\s*[:.#-]?\s*[A-Z0-9-]{4,}\b", re.IGNORECASE)
_BATCH_YEAR_RE = re.compile(r"\b20\d{2}\s*[-–/]\s*20\d{2}\b")

_NON_ID_INVOICE_MARKERS = (
    "tax invoice",
    "subtotal",
    "total paid",
    "masala",
    "restaurant",
    "cafe",
    "menu",
    "bill no",
    "gstin",
    "thank you for shopping",
    "order summary",
)


def _run_winrt_ocr_on_image(img: Image.Image) -> str:
    """Run offline Windows WinRT OCR on a PIL Image without shelling user filenames."""
    if not os.path.isfile(WINRT_OCR_SCRIPT):
        return ""

    # Upscale moderate-resolution uploads so small text on cards reads accurately
    w, h = img.size
    min_dim = min(w, h)
    work_img = img
    if min_dim < 700:
        scale = min(2.5, 900.0 / max(1, min_dim))
        work_img = img.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.LANCZOS)

    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
            tmp_path = tf.name
        work_img.save(tmp_path, format="PNG")
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", WINRT_OCR_SCRIPT, tmp_path],
            capture_output=True,
            text=True,
            timeout=12,
        )
        if proc.returncode == 0:
            return (proc.stdout or "").strip()
        return ""
    except Exception:
        return ""
    finally:
        if tmp_path and os.path.isfile(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def _has_aadhaar_signals(text_low: str, text_orig: str) -> Tuple[bool, List[str]]:
    hits: List[str] = []
    kw_hits = [kw for kw in _AADHAAR_KEYWORDS if kw in text_low]
    has_num = bool(_AADHAAR_NUM_RE.search(text_orig) or _AADHAAR_MASKED_RE.search(text_orig))
    govt_ctx = any(k in text_low for k in ("government of india", "govt of india", "govt. of india", "india", "dob", "year of birth", "yob", "male", "female"))

    if kw_hits:
        hits.extend(kw_hits)
    if has_num:
        hits.append("aadhaar_number")
    if govt_ctx:
        hits.append("govt_dob_context")

    is_valid = bool(kw_hits) or (has_num and govt_ctx)
    return is_valid, hits


def _has_pan_signals(text_low: str, text_orig: str) -> Tuple[bool, List[str]]:
    hits: List[str] = []
    kw_hits = [kw for kw in _PAN_KEYWORDS if kw in text_low]
    upper_clean = text_orig.upper()
    has_pan_num = bool(_PAN_NUM_RE.search(upper_clean))
    if kw_hits:
        hits.extend(kw_hits)
    if has_pan_num:
        hits.append("pan_number")

    is_invoice = any(m in text_low for m in _NON_ID_INVOICE_MARKERS)
    if is_invoice and not kw_hits:
        return False, hits

    is_valid = has_pan_num or (len(kw_hits) >= 1 and ("permanent account" in text_low or "income tax" in text_low))
    return is_valid, hits


def _has_other_govt_id_signals(text_low: str, text_orig: str) -> Tuple[bool, List[str]]:
    hits: List[str] = []
    upper = text_orig.upper()

    dl_kws = [k for k in _DL_KEYWORDS if k in text_low]
    if dl_kws or (_DL_NUM_RE.search(upper) and any(k in text_low for k in ("dob", "valid", "name", "india", "licen", "motor"))):
        hits.extend(dl_kws or ["dl_number"])
        return True, hits

    voter_kws = [k for k in _VOTER_KEYWORDS if k in text_low]
    if voter_kws or (_VOTER_NUM_RE.search(upper) and any(k in text_low for k in ("identity", "india", "dob", "age", "father", "husband"))):
        hits.extend(voter_kws or ["voter_epic"])
        return True, hits

    pass_kws = [k for k in _PASSPORT_KEYWORDS if k in text_low]
    if len(pass_kws) >= 2 or _PASSPORT_MRZ_RE.search(text_low):
        hits.extend(pass_kws or ["passport_mrz"])
        return True, hits

    generic_kws = [k for k in _GOVT_GENERIC_KEYWORDS if k in text_low]
    id_context = any(k in text_low for k in ("identity card", "id card", "dob", "date of birth", "valid", "citizen", "card no", "id no"))
    if generic_kws and id_context:
        hits.extend(generic_kws)
        return True, hits

    return False, hits


def _has_college_id_signals(text_low: str, text_orig: str) -> Tuple[bool, List[str]]:
    hits = [kw for kw in _COLLEGE_KEYWORDS if kw in text_low]
    upper = text_orig.upper()
    if _USN_RE.search(upper):
        hits.append("usn_pattern")
    if _STUDENT_ID_RE.search(text_orig):
        hits.append("student_id_field")
    if _BATCH_YEAR_RE.search(text_orig):
        hits.append("academic_batch")

    is_invoice = any(m in text_low for m in _NON_ID_INVOICE_MARKERS)
    if is_invoice and len(hits) < 2:
        return False, hits

    is_valid = len(set(hits)) >= 2
    return is_valid, list(dict.fromkeys(hits))


def _classify_ocr_text(ocr_text: str, clean_type: str) -> Tuple[bool, Optional[Dict[str, object]], str]:
    """
    Evaluate OCR text against `clean_type` rules.
    Returns: (matched, result_dict_if_matched, error_message_if_not_matched)
    """
    compact_len = len(re.sub(r"[^A-Za-z0-9]", "", ocr_text))
    if compact_len < 10:
        return (
            False,
            None,
            "Could not detect legible ID text in the uploaded image. Please upload a clear, well-lit photo of your College ID or Government ID card (not a random image, selfie, or blank picture).",
        )

    text_low = " ".join(ocr_text.lower().split())
    text_orig = " ".join(ocr_text.split())

    aadhaar_ok, aadhaar_hits = _has_aadhaar_signals(text_low, text_orig)
    pan_ok, pan_hits = _has_pan_signals(text_low, text_orig)
    govt_other_ok, govt_other_hits = _has_other_govt_id_signals(text_low, text_orig)
    college_ok, college_hits = _has_college_id_signals(text_low, text_orig)

    if clean_type == "aadhaar":
        if aadhaar_ok:
            return True, {"verified": True, "matched_type": "aadhaar", "signals": aadhaar_hits}, ""
        if college_ok:
            return False, None, "Uploaded image looks like a College ID Card, not an Aadhaar Card. Please switch document type or upload your Aadhaar Card."
        if pan_ok:
            return False, None, "Uploaded image looks like a PAN Card, not an Aadhaar Card. Please switch document type to PAN Card or upload your Aadhaar Card."
        return False, None, "Uploaded image does not appear to be a valid Aadhaar Card. Please upload a clear Aadhaar Card photo showing 'Government of India' / Aadhaar details."

    if clean_type == "pan":
        if pan_ok:
            return True, {"verified": True, "matched_type": "pan", "signals": pan_hits}, ""
        if aadhaar_ok:
            return False, None, "Uploaded image looks like an Aadhaar Card, not a PAN Card. Please switch document type to Aadhaar Card or upload your PAN Card."
        if college_ok:
            return False, None, "Uploaded image looks like a College ID Card, not a PAN Card."
        return False, None, "Uploaded image does not appear to be a valid PAN Card. Please upload a clear PAN Card photo showing 'Income Tax Department' and your PAN number."

    if clean_type == "govt_id":
        if aadhaar_ok:
            return True, {"verified": True, "matched_type": "aadhaar", "signals": aadhaar_hits}, ""
        if pan_ok:
            return True, {"verified": True, "matched_type": "pan", "signals": pan_hits}, ""
        if govt_other_ok:
            return True, {"verified": True, "matched_type": "govt_id", "signals": govt_other_hits}, ""
        if college_ok:
            return False, None, "Uploaded image looks like a College ID Card. If uploading a College ID, select 'College ID Card'; otherwise upload Aadhaar, PAN, Voter ID, Driving License, or Passport."
        return False, None, "Uploaded image could not be verified as a Government ID (Aadhaar, PAN, Voter ID, Driving License, or Passport). Please upload a clear photo of an official ID card."

    if clean_type == "college_id":
        if college_ok:
            return True, {"verified": True, "matched_type": "college_id", "signals": college_hits}, ""
        if aadhaar_ok or pan_ok or govt_other_ok:
            return False, None, "Uploaded document appears to be a Government ID (Aadhaar/PAN/Govt ID), not a College ID Card. Please upload your official College ID Card."
        return False, None, "Uploaded image does not appear to be a valid College ID Card. Please upload a clear photo showing your college/institute name and student USN/ID details."

    raise ValueError("Unsupported ID document type.")


def verify_uploaded_id_image(raw_bytes: bytes, doc_type: str) -> Dict[str, object]:
    """
    Validate that `raw_bytes` is a non-corrupt, sufficiently sized image containing legible text
    and matching document markers for `doc_type` ('college_id', 'aadhaar', 'pan', 'govt_id').

    Raises ValueError with an actionable user-facing message when validation fails.
    """
    clean_type = str(doc_type or "").strip().lower()
    if clean_type not in ("college_id", "aadhaar", "pan", "govt_id"):
        raise ValueError("Unsupported ID document type.")

    try:
        img = Image.open(io.BytesIO(raw_bytes))
        img = ImageOps.exif_transpose(img)
        img.load()
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ValueError("Uploaded file is corrupted or not a readable image. Please upload a valid PNG, JPG, or WEBP photo.") from exc

    width, height = img.size
    if width < MIN_ID_WIDTH or height < MIN_ID_HEIGHT:
        raise ValueError(
            f"Uploaded image resolution ({width}x{height}) is too small. Please upload a clear photo of your ID card (minimum {MIN_ID_WIDTH}x{MIN_ID_HEIGHT} pixels)."
        )

    gray = np.asarray(img.convert("L"), dtype=np.float32)
    if float(np.std(gray)) < MIN_LUMA_STD:
        raise ValueError("Uploaded image appears blank or monochrome. Please upload a clear photo of an actual ID card.")

    # Fast 0-degree OCR pass first; retry rotated/contrast-enhanced passes only if needed
    ocr_0 = _run_winrt_ocr_on_image(img)
    matched, result, best_err = _classify_ocr_text(ocr_0, clean_type)
    if matched and result is not None:
        return result

    # If 0-degree pass already clearly recognized a mismatched ID or non-ID invoice, reject immediately
    text_low_0 = " ".join(ocr_0.lower().split())
    if any(marker in text_low_0 for marker in ("looks like", "appears to be")) or (
        len(re.sub(r"[^A-Za-z0-9]", "", ocr_0)) >= 25
        and ("not an " in best_err or "not a " in best_err or any(m in text_low_0 for m in _NON_ID_INVOICE_MARKERS))
    ):
        raise ValueError(best_err)

    enhanced = ImageOps.autocontrast(img.convert("RGB"))
    for angle in (90, 270, 180, 0):
        cand_img = enhanced if angle == 0 else enhanced.rotate(angle, expand=True)
        cand_text = _run_winrt_ocr_on_image(cand_img)
        ok_rot, res_rot, err_rot = _classify_ocr_text(cand_text, clean_type)
        if ok_rot and res_rot is not None:
            return res_rot
        if len(re.sub(r"[^A-Za-z0-9]", "", cand_text)) > len(re.sub(r"[^A-Za-z0-9]", "", ocr_0)):
            best_err = err_rot

    raise ValueError(best_err)
