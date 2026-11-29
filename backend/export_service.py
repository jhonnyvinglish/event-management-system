"""
Registration & Attendance Roster Export Service (PDF & Word .docx)
KLS VDIT Event Management System - Department of CSE (AI & ML)

Generates native vector PDF 1.4 documents and standards-compliant OOXML (.docx)
documents using only Python's standard library for zero external runtime risk.
"""

import io
import zipfile
from xml.sax.saxutils import escape as xml_escape


def _clean_pdf_text(text: str, max_len: int = 80) -> str:
    """Normalize text to ASCII/WinAnsi and truncate with ellipsis when over width."""
    s = str(text or "")
    replacements = {
        "₹": "Rs.",
        "—": "-",
        "–": "-",
        "·": "-",
        "•": "-",
        "\u00a0": " ",
    }
    for src, dst in replacements.items():
        s = s.replace(src, dst)
    s = " ".join(s.split())
    s = s.encode("latin-1", "replace").decode("latin-1")
    if max_len > 3 and len(s) > max_len:
        s = s[: max_len - 3] + "..."
    return s


def _pdf_literal(text: str) -> str:
    """Escape a string literal for PDF content streams."""
    return (
        text.replace("\\", "\\\\")
        .replace("(", "\\(")
        .replace(")", "\\)")
    )


def generate_roster_pdf(report: dict) -> bytes:
    """Generate a multi-page A4 landscape PDF 1.4 registration and attendance report."""
    event = report.get("event") or {}
    summary = report.get("summary") or {}
    rows = report.get("rows") or []
    generated_at = report.get("generated_at") or ""

    page_w = 842
    page_h = 595
    margin_x = 34
    table_w = page_w - 2 * margin_x

    ev_title = event.get("title") or "All Campus Events"
    ev_meta = (
        f"Event: {ev_title} ({event.get('event_id', 'ALL')})  |  "
        f"Date: {event.get('date', 'All')}  |  "
        f"Venue: {event.get('venue', 'Multiple')}  |  "
        f"Status: {event.get('status', 'Active')}"
    )
    kpi_line = (
        f"Registrants: {summary.get('total_registrants', 0)}   |   "
        f"Total Members: {summary.get('total_members', 0)}   |   "
        f"Attended Members: {summary.get('attended_members', 0)}   |   "
        f"Pending Members: {summary.get('pending_members', 0)}   |   "
        f"Generated: {generated_at}"
    )

    columns = [
        ("#", 38, 28, 4),
        ("Name", 70, 128, 22),
        ("Email", 204, 168, 29),
        ("College / Institution", 378, 152, 26),
        ("Members", 536, 58, 8),
        ("Attendance", 600, 118, 20),
        ("Timestamp / ID", 724, 80, 19),
    ]

    def _build_header_ops(ops: list[str], page_num: int):
        # Dark top banner
        ops.append(f"0.07 0.09 0.13 rg {margin_x} {page_h - 76} {table_w} 46 re f")
        ops.append("1 1 1 rg BT /F2 14 Tf 46 544 Td (" + _pdf_literal(_clean_pdf_text("KLS VDIT Campus Events - Registration & Attendance Roster", 90)) + ") Tj ET")
        ops.append("0.72 0.78 0.88 rg BT /F1 8.5 Tf 46 527 Td (" + _pdf_literal(_clean_pdf_text(ev_meta, 130)) + ") Tj ET")

        # KPI summary band
        ops.append(f"0.94 0.96 0.98 rg {margin_x} 494 {table_w} 20 re f")
        ops.append("0.12 0.16 0.23 rg BT /F2 8.5 Tf 44 501 Td (" + _pdf_literal(_clean_pdf_text(kpi_line, 135)) + ") Tj ET")

        # Table header bar
        hdr_y = 468
        ops.append(f"0.15 0.22 0.35 rg {margin_x} {hdr_y} {table_w} 20 re f")
        for label, col_x, _, max_chars in columns:
            ops.append("1 1 1 rg BT /F2 8.5 Tf " + f"{col_x} {hdr_y + 6} Td (" + _pdf_literal(_clean_pdf_text(label, max_chars)) + ") Tj ET")
        return hdr_y - 18

    pages_ops: list[list[str]] = []
    cur_ops: list[str] = []
    cur_y = _build_header_ops(cur_ops, 1)

    if not rows:
        cur_ops.append("0.35 0.40 0.48 rg BT /F1 10 Tf 44 430 Td (No registrations found for this selection.) Tj ET")
        pages_ops.append(cur_ops)
    else:
        for idx, row in enumerate(rows, start=1):
            if cur_y < 52:
                pages_ops.append(cur_ops)
                cur_ops = []
                cur_y = _build_header_ops(cur_ops, len(pages_ops) + 1)

            if idx % 2 == 0:
                cur_ops.append(f"0.96 0.97 0.99 rg {margin_x} {cur_y - 5} {table_w} 18 re f")
            cur_ops.append(f"0.86 0.89 0.93 RG 0.4 w {margin_x} {cur_y - 5} m {margin_x + table_w} {cur_y - 5} l S")

            att_str = f"{row.get('attendance_status', 'Pending')} ({row.get('attended_members', 0)}/{row.get('member_count', 1)})"
            ts_str = row.get("attended_at") or row.get("registered_at") or row.get("primary_reg_id") or ""
            vals = [
                str(idx),
                str(row.get("name") or row.get("usn") or ""),
                str(row.get("email") or ""),
                str(row.get("college") or ""),
                str(row.get("member_count") or 1),
                att_str,
                str(ts_str)[:16],
            ]
            for (_, col_x, _, max_chars), val in zip(columns, vals):
                cur_ops.append("0.10 0.13 0.18 rg BT /F1 8 Tf " + f"{col_x} {cur_y} Td (" + _pdf_literal(_clean_pdf_text(val, max_chars)) + ") Tj ET")
            cur_y -= 18
        pages_ops.append(cur_ops)

    # Assemble PDF 1.4 objects cleanly with exact xref byte offsets
    total_pages = len(pages_ops)
    objects: list[bytes] = []

    def _add_obj(payload: bytes) -> int:
        objects.append(payload)
        return len(objects)

    catalog_id = _add_obj(b"")  # 1
    pages_id = _add_obj(b"")    # 2
    f1_id = _add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    f2_id = _add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")

    page_ids: list[int] = []
    for p_idx, ops in enumerate(pages_ops, start=1):
        footer = f"Generated by KLS VDIT Event Management System   |   Page {p_idx} of {total_pages}"
        ops.append("0.45 0.50 0.58 rg BT /F1 8 Tf 34 22 Td (" + _pdf_literal(_clean_pdf_text(footer, 110)) + ") Tj ET")
        stream_bytes = ("\n".join(ops) + "\n").encode("latin-1", "replace")
        content_id = _add_obj(
            f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii") + stream_bytes + b"endstream"
        )
        page_id = _add_obj(
            (
                f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 {page_w} {page_h}] "
                f"/Resources << /Font << /F1 {f1_id} 0 R /F2 {f2_id} 0 R >> >> "
                f"/Contents {content_id} 0 R >>"
            ).encode("ascii")
        )
        page_ids.append(page_id)

    kids_str = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[catalog_id - 1] = f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("ascii")
    objects[pages_id - 1] = f"<< /Type /Pages /Kids [{kids_str}] /Count {len(page_ids)} >>".encode("ascii")

    out = io.BytesIO()
    out.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = [0]
    for obj_num, body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(f"{obj_num} 0 obj\n".encode("ascii"))
        out.write(body)
        out.write(b"\nendobj\n")

    xref_pos = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    out.write(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.write(f"{off:010d} 00000 n \n".encode("ascii"))

    out.write(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("ascii")
    )
    return out.getvalue()


def generate_roster_docx(report: dict) -> bytes:
    """Generate an OOXML Word (.docx) registration and attendance roster document."""
    event = report.get("event") or {}
    summary = report.get("summary") or {}
    rows = report.get("rows") or []
    generated_at = report.get("generated_at") or ""

    ev_title = event.get("title") or "All Campus Events"
    subtitle = (
        f"Event: {ev_title} ({event.get('event_id', 'ALL')}) | "
        f"Date: {event.get('date', 'All')} | "
        f"Venue: {event.get('venue', 'Multiple')} | "
        f"Status: {event.get('status', 'Active')}"
    )
    kpi_text = (
        f"Registrants: {summary.get('total_registrants', 0)}   |   "
        f"Total Members: {summary.get('total_members', 0)}   |   "
        f"Attended Members: {summary.get('attended_members', 0)}   |   "
        f"Pending Members: {summary.get('pending_members', 0)}   |   "
        f"Generated: {generated_at}"
    )

    col_widths = [650, 2300, 3150, 2700, 1200, 2200, 2200]
    headers = ["#", "Name", "Email", "College / Institution", "Members", "Attendance", "Timestamp / ID"]

    def _cell(text: str, width: int, bold: bool = False, fill: str = "", color: str = "111827") -> str:
        shd = f'<w:shd w:val="clear" w:color="auto" w:fill="{fill}"/>' if fill else ""
        b_tag = "<w:b/>" if bold else ""
        safe_txt = xml_escape(str(text or ""))
        return (
            f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/>{shd}'
            f'<w:tcMar><w:top w:w="90" w:type="dxa"/><w:bottom w:w="90" w:type="dxa"/>'
            f'<w:left w:w="110" w:type="dxa"/><w:right w:w="110" w:type="dxa"/></w:tcMar>'
            f'</w:tcPr><w:p><w:r><w:rPr>{b_tag}<w:color w:val="{color}"/><w:sz w:val="18"/></w:rPr>'
            f'<w:t xml:space="preserve">{safe_txt}</w:t></w:r></w:p></w:tc>'
        )

    header_row = (
        '<w:tr><w:trPr><w:tblHeader/></w:trPr>'
        + "".join(_cell(h, w, bold=True, fill="1E293B", color="FFFFFF") for h, w in zip(headers, col_widths))
        + "</w:tr>"
    )

    body_rows = []
    if not rows:
        empty_cells = _cell("No registrations found for this selection.", sum(col_widths), fill="F8FAFC")
        body_rows.append(f"<w:tr>{empty_cells}</w:tr>")
    else:
        for idx, row in enumerate(rows, start=1):
            fill = "F8FAFC" if idx % 2 == 0 else "FFFFFF"
            att_str = f"{row.get('attendance_status', 'Pending')} ({row.get('attended_members', 0)}/{row.get('member_count', 1)})"
            ts_str = row.get("attended_at") or row.get("registered_at") or row.get("primary_reg_id") or ""
            vals = [
                str(idx),
                str(row.get("name") or row.get("usn") or ""),
                str(row.get("email") or ""),
                str(row.get("college") or ""),
                str(row.get("member_count") or 1),
                att_str,
                str(ts_str)[:19],
            ]
            body_rows.append("<w:tr>" + "".join(_cell(v, w, fill=fill) for v, w in zip(vals, col_widths)) + "</w:tr>")

    grid_cols = "".join(f'<w:gridCol w:w="{w}"/>' for w in col_widths)
    table_xml = (
        '<w:tbl>'
        '<w:tblPr><w:tblW w:w="14400" w:type="dxa"/>'
        '<w:tblBorders>'
        '<w:top w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
        '<w:bottom w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
        '<w:left w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
        '<w:right w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
        '<w:insideH w:val="single" w:sz="4" w:space="0" w:color="E2E8F0"/>'
        '<w:insideV w:val="single" w:sz="4" w:space="0" w:color="E2E8F0"/>'
        '</w:tblBorders></w:tblPr>'
        f'<w:tblGrid>{grid_cols}</w:tblGrid>'
        f'{header_row}{"".join(body_rows)}'
        '</w:tbl>'
    )

    document_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:body>'
        '<w:p><w:r><w:rPr><w:b/><w:color w:val="0F172A"/><w:sz w:val="30"/></w:rPr>'
        '<w:t>KLS VDIT Campus Events - Registration &amp; Attendance Roster</w:t></w:r></w:p>'
        '<w:p><w:r><w:rPr><w:color w:val="334155"/><w:sz w:val="20"/></w:rPr>'
        f'<w:t>{xml_escape(subtitle)}</w:t></w:r></w:p>'
        '<w:p><w:r><w:rPr><w:b/><w:color w:val="1D4ED8"/><w:sz w:val="18"/></w:rPr>'
        f'<w:t>{xml_escape(kpi_text)}</w:t></w:r></w:p>'
        f'{table_xml}'
        '<w:sectPr>'
        '<w:pgSz w:w="15840" w:h="12240" w:orient="landscape"/>'
        '<w:pgMar w:top="720" w:right="720" w:bottom="720" w:left="720" w:header="720" w:footer="720" w:gutter="0"/>'
        '</w:sectPr>'
        '</w:body></w:document>'
    )

    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
        '</Types>'
    )

    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        '</Relationships>'
    )

    doc_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        '</Relationships>'
    )

    styles_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri"/></w:rPr></w:rPrDefault></w:docDefaults>'
        '</w:styles>'
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", root_rels)
        zf.writestr("word/_rels/document.xml.rels", doc_rels)
        zf.writestr("word/styles.xml", styles_xml)
        zf.writestr("word/document.xml", document_xml)
    return buf.getvalue()
