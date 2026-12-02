from io import BytesIO
from pathlib import Path

from docx import Document
from docx.text.paragraph import Paragraph
from pypdf import PdfReader


def extract_document(file_bytes: bytes, filename: str) -> str:
    """Extract selectable text from an uploaded PDF or DOCX file."""
    suffix = Path(filename).suffix.lower()

    if suffix == ".pdf":
        reader = PdfReader(BytesIO(file_bytes))
        extracted = []
        for page_number, page in enumerate(reader.pages, start=1):
            page_text = page.extract_text() or ""
            if page_text.strip():
                extracted.append(f"[Page {page_number}]\n{page_text}")
        return "\n\n".join(extracted).strip()

    if suffix == ".docx":
        document = Document(BytesIO(file_bytes))
        lines = []
        for block in document.iter_inner_content():
            if isinstance(block, Paragraph):
                if block.text.strip():
                    lines.append(block.text.strip())
                continue
            for row in block.rows:
                values = [cell.text.strip() for cell in row.cells]
                if any(values):
                    lines.append(" | ".join(values))
        return "\n".join(lines).strip()

    raise ValueError("Unsupported file type. Please upload a PDF or DOCX document.")
