"""Synthetic investigation reports (never real reports): a text PDF with a blank 'scanned' page, and DOCX files
with a different heading layout and explicit page breaks."""

import io

from docx import Document

REPORT_A = [
    """INCIDENT INVESTIGATION REPORT
Incident Title: Steam line flange leak
Incident Reference: INC-2025-041
Incident Date: 14/03/2025
Site: North Utilities Plant
Equipment: P-101A feed pump
Executive Summary
On 14/03/2025 a flange on the steam line to pump P-101A leaked at 3.5 bar. Nobody was injured.
Actual Consequences: Minor steam release, no injury.
Potential Consequences: Serious burn injury to an operator.""",
    """Sequence of Events
14/03/2025 08:00 Operator started pump P-101A after maintenance.
14/03/2025 08:20 Steam leak noticed at the pump discharge flange.
14/03/2025 08:35 Line isolated and depressurised by the shift team.
Findings
The flange gasket fitted was the wrong rating for the steam line pressure and temperature.
The gasket was installed during maintenance without a material check against the line specification.""",
    """Root Causes
1. Gasket material verification was not part of the maintenance procedure for steam line flanges.
Contributing Factors
1. The gasket store held mixed ratings without labels, so the wrong gasket rating was easy to pick.
Recommendations
1. Add a gasket material verification step to the maintenance procedure for steam line flanges.
2. Label gasket ratings clearly in the gasket store.
3. Review emergency lighting levels in building seven.
Lessons Learned
1. Always verify the gasket rating against the line specification before installation.""",
    "",  # page 4: scanned image only - must be reported as needing OCR, never as extracted
]


def pdf_bytes(pages: list[str]) -> bytes:
    """Minimal text PDF (Helvetica), one content stream per page."""
    objects: list[bytes] = []

    def esc(s: str) -> str:
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    n = len(pages)
    page_ids = [4 + 2 * i for i in range(n)]
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(f"<< /Type /Pages /Kids [{' '.join(f'{p} 0 R' for p in page_ids)}] /Count {n} >>".encode())
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    for i, text in enumerate(pages):
        lines = text.splitlines()
        stream = "BT /F1 10 Tf 40 800 Td 13 TL " + " ".join(f"({esc(ln)}) Tj T*" for ln in lines) + " ET" if lines else ""
        data = stream.encode("latin-1")
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R >> >> "
                       f"/Contents {page_ids[i] + 1} 0 R >>".encode())
        objects.append(f"<< /Length {len(data)} >>\nstream\n".encode() + data + b"\nendstream")
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(out.tell())
        out.write(f"{number} 0 obj\n".encode() + body + b"\nendobj\n")
    xref = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for off in offsets:
        out.write(f"{off:010d} 00000 n \n".encode())
    out.write(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return out.getvalue()


def docx_report(pages: list[list[str]]) -> bytes:
    doc = Document()
    for i, lines in enumerate(pages):
        if i:
            doc.add_page_break()
        for line in lines:
            doc.add_paragraph(line)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


REPORT_B = [  # a witness statement pack for the SAME incident, different layout, conflicting details
    ["Event Details", "Incident No: INC-2025-041", "Date of Incident: 15/03/2025",
     "Witness Statements", "The operator stated that pump P-101B was started at 08:00 after maintenance."],
    ["Timeline", "15/03/2025 08:00 Pump started after maintenance work.",
     "15/03/2025 08:25 Leak reported by the field operator to the control room."],
]
REPORT_C = [["Incident Details", "Incident Reference: INC-2024-999", "Incident Date: 02/02/2024",
             "Summary", "A forklift reversed into a racking upright in the warehouse."]]
