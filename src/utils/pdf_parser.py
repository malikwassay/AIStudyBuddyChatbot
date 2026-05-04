import re
from pathlib import Path
from typing import Union


def _clean_text(text: str) -> str:
    """Normalise whitespace and remove junk characters common in PDF extraction."""
    text = re.sub(r"\x00", "", text)           # null bytes
    text = re.sub(r"[ \t]+", " ", text)        # collapse horizontal whitespace
    text = re.sub(r"\n{3,}", "\n\n", text)     # collapse excessive blank lines
    text = text.strip()
    return text


def parse_pdf(file_path: Union[str, Path]) -> str:
    """
    Extract and clean all text from a PDF file.
    Returns the full text as a single string.
    """
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise ImportError("pypdf is required for PDF parsing: pip install pypdf") from exc

    reader = PdfReader(str(file_path))
    pages = []
    for page in reader.pages:
        text = page.extract_text() or ""
        pages.append(text)

    combined = "\n\n".join(pages)
    return _clean_text(combined)


def parse_pdf_bytes(data: bytes) -> str:
    """Extract text from raw PDF bytes (e.g. from an upload)."""
    import io
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise ImportError("pypdf is required: pip install pypdf") from exc

    reader = PdfReader(io.BytesIO(data))
    pages = [page.extract_text() or "" for page in reader.pages]
    return _clean_text("\n\n".join(pages))


def parse_text(raw: str) -> str:
    """Minimal cleanup for plain-text input."""
    return _clean_text(raw)
