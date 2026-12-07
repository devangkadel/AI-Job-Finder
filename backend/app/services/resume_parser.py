"""Resume upload validation and text extraction (PDF, DOCX, TXT/MD)."""
from __future__ import annotations

import io
import logging
import zipfile

from ..errors import FileTooLargeError, InvalidFileError, ResumeParseError, UnsupportedFileTypeError

log = logging.getLogger("jobfinder.parser")

ALLOWED_EXT = {".pdf", ".docx", ".txt", ".md"}
MAX_PDF_PAGES = 15


def detect_kind(filename: str, data: bytes) -> str:
    """Trust magic bytes over the filename/content-type the client sent."""
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in (filename or "") else ""
    if ext not in ALLOWED_EXT:
        raise UnsupportedFileTypeError("Unsupported file type. Please upload a PDF, DOCX or TXT resume.")
    if data.startswith(b"%PDF-"):
        kind = "pdf"
    elif data.startswith(b"PK\x03\x04"):
        kind = "docx"
    elif b"\x00" not in data[:2048]:
        kind = "txt"
    else:
        raise InvalidFileError("File content does not look like a PDF, DOCX or text file.")
    if (ext == ".pdf") != (kind == "pdf") or (ext == ".docx") != (kind == "docx"):
        raise InvalidFileError("File content does not match its extension.")
    return kind


def extract_text(filename: str, data: bytes, max_bytes: int) -> str:
    if not data:
        raise InvalidFileError("The uploaded file is empty.")
    if len(data) > max_bytes:
        raise FileTooLargeError(f"File is too large. Maximum size is {max_bytes // (1024 * 1024)} MB.")
    kind = detect_kind(filename, data)
    try:
        if kind == "pdf":
            text = _pdf(data)
        elif kind == "docx":
            text = _docx(data)
        else:
            text = data.decode("utf-8", errors="replace")
    except (InvalidFileError, ResumeParseError):
        raise
    except Exception as exc:  # parser libs raise many exception types on corrupt input
        log.warning("Resume parse failure (%s): %s", kind, exc)
        raise ResumeParseError("Could not read the resume. The file may be corrupted or password protected.") from exc
    if len(text.strip()) < 40:
        raise ResumeParseError(
            "Very little text could be extracted. Scanned/image-only resumes are not supported - upload a text-based file."
        )
    return text


def _pdf(data: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted:
        raise ResumeParseError("Password-protected PDFs are not supported.")
    return "\n".join((page.extract_text() or "") for page in reader.pages[:MAX_PDF_PAGES])


def _docx(data: bytes) -> str:
    from docx import Document

    # zip-bomb guard: refuse archives that expand absurdly
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        if sum(i.file_size for i in zf.infolist()) > 50 * 1024 * 1024:
            raise InvalidFileError("Document expands to an unreasonable size.")
    doc = Document(io.BytesIO(data))
    parts = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            parts.extend(c.text for c in row.cells)
    return "\n".join(parts)
