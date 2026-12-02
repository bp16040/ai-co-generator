from io import BytesIO
from xml.sax.saxutils import escape

from docx import Document
from openpyxl import Workbook
from openpyxl.styles import Alignment
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _outcome_rows(result):
    return [
        [
            co.get("co_id", ""),
            co.get("statement", ""),
            co.get("bt_level", ""),
            co.get("bt_category", ""),
            co.get("action_verb", ""),
            ", ".join(str(x) for x in co.get("mapped_units", [])),
        ]
        for co in result.get("course_outcomes", [])
    ]


def make_docx(metadata: dict, result: dict, validation: dict) -> bytes:
    doc = Document()
    doc.add_heading("Course Outcomes", 0)
    fields = [
        ("Subject", "subject"),
        ("Course Code", "course_code"), ("Semester", "semester"),
        ("Academic Year / Batch", "academic_year"),
    ]
    for label, key in fields:
        if metadata.get(key):
            paragraph = doc.add_paragraph()
            paragraph.add_run(f"{label}: ").bold = True
            paragraph.add_run(str(metadata[key]))

    doc.add_heading("Course Outcome Statements", level=1)
    for co in result.get("course_outcomes", []):
        paragraph = doc.add_paragraph()
        paragraph.add_run(f"{co.get('co_id', '')}: ").bold = True
        paragraph.add_run(co.get("statement", ""))
        doc.add_paragraph(
            f"Bloom level: {co.get('bt_level', '')} ({co.get('bt_category', '')}) | "
            f"Action verb: {co.get('action_verb', '')} | "
            f"Mapped units: {', '.join(map(str, co.get('mapped_units', [])))}"
        )

    doc.add_heading("Automated Validation", level=1)
    doc.add_paragraph("Status: " + ("Passed" if validation.get("passed") else "Review required"))
    for item in validation.get("checks", []):
        doc.add_paragraph(
            ("PASS: " if item.get("passed") else "REVIEW: ") + item.get("message", "")
        )
    for warning in validation.get("warnings", []):
        doc.add_paragraph("Review note: " + warning)

    buffer = BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def make_xlsx(metadata: dict, result: dict, validation: dict) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Course Outcomes"
    for label, key in [
        ("Subject", "subject"),
        ("Course Code", "course_code"), ("Semester", "semester"),
        ("Academic Year / Batch", "academic_year"),
    ]:
        sheet.append([label, str(metadata.get(key) or "")])
        sheet.cell(row=sheet.max_row, column=2).data_type = "s"

    sheet.append([])
    sheet.append(["CO", "Outcome Statement", "BT Level", "BT Category", "Action Verb", "Mapped Units"])
    header_row = sheet.max_row
    for row in _outcome_rows(result):
        sheet.append(row)

    first_outcome_row = header_row + 1
    sheet.freeze_panes = f"A{first_outcome_row}"
    sheet.auto_filter.ref = f"A{header_row}:F{sheet.max_row}"
    for column, width in zip("ABCDEF", [12, 85, 14, 18, 20, 18]):
        sheet.column_dimensions[column].width = width
    if sheet.max_row >= first_outcome_row:
        alignment = Alignment(wrap_text=True, vertical="top")
        for row in sheet.iter_rows(min_row=first_outcome_row):
            for cell in row:
                cell.data_type = "s"
                cell.alignment = alignment

    validation_sheet = workbook.create_sheet("Validation")
    validation_sheet.append(["Check", "Status"])
    for item in validation.get("checks", []):
        validation_sheet.append([
            item.get("message", ""),
            "PASS" if item.get("passed") else "REVIEW",
        ])
    for warning in validation.get("warnings", []):
        validation_sheet.append([warning, "REVIEW NOTE"])
    validation_sheet.column_dimensions["A"].width = 110
    validation_sheet.column_dimensions["B"].width = 18

    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def make_pdf(metadata: dict, result: dict, validation: dict) -> bytes:
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer, pagesize=landscape(A4),
        rightMargin=12 * mm, leftMargin=12 * mm,
        topMargin=12 * mm, bottomMargin=12 * mm,
    )
    styles = getSampleStyleSheet()
    story = [Paragraph("Course Outcomes", styles["Title"]), Spacer(1, 5 * mm)]

    for label, key in [
        ("Subject", "subject"),
        ("Course Code", "course_code"), ("Semester", "semester"),
        ("Academic Year / Batch", "academic_year"),
    ]:
        if metadata.get(key):
            story.append(Paragraph(
                f"<b>{escape(label)}:</b> {escape(str(metadata[key]))}",
                styles["BodyText"],
            ))

    story.append(Spacer(1, 4 * mm))
    headers = ["CO", "Outcome statement", "BT", "Category", "Action verb", "Units"]
    data = [[Paragraph(f"<b>{escape(x)}</b>", styles["BodyText"]) for x in headers]]
    for row in _outcome_rows(result):
        data.append([Paragraph(escape(str(value)), styles["BodyText"]) for value in row])

    table = Table(
        data,
        colWidths=[16 * mm, 145 * mm, 15 * mm, 25 * mm, 27 * mm, 18 * mm],
        repeatRows=1,
    )
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#243B53")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F5F8")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(table)
    story.append(Spacer(1, 5 * mm))
    story.append(Paragraph(
        "Automated validation: " + ("Passed" if validation.get("passed") else "Review required"),
        styles["Heading2"],
    ))
    for item in validation.get("checks", []):
        prefix = "PASS: " if item.get("passed") else "REVIEW: "
        story.append(Paragraph(escape(prefix + item.get("message", "")), styles["BodyText"]))
    for warning in validation.get("warnings", []):
        story.append(Paragraph(escape("Review note: " + warning), styles["BodyText"]))

    document.build(story)
    return buffer.getvalue()
