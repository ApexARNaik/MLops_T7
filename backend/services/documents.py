"""Safe local document extraction and chunking."""
from __future__ import annotations

import re
from pathlib import Path

from backend.config.integrations import settings


class DocumentProcessingError(ValueError):
    pass


def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\x00", " ")).strip()


def extract_text(path: str | Path, file_type: str) -> str:
    source = Path(path)
    kind = file_type.lower().lstrip(".")
    try:
        if kind == "txt":
            text = source.read_text(encoding="utf-8", errors="replace")
        elif kind == "pdf":
            import pymupdf
            document = pymupdf.open(source)
            try:
                text = "\n".join(page.get_text() for page in document)
            finally:
                document.close()
        elif kind == "docx":
            from docx import Document
            document = Document(source)
            text = "\n".join(paragraph.text for paragraph in document.paragraphs)
        elif kind == "pptx":
            from pptx import Presentation
            presentation = Presentation(source)
            text = "\n".join(
                shape.text for slide in presentation.slides for shape in slide.shapes if hasattr(shape, "text")
            )
        else:
            raise DocumentProcessingError(f"Unsupported document type: {kind}")
    except DocumentProcessingError:
        raise
    except ImportError as exc:
        raise DocumentProcessingError(f"The {kind.upper()} document processor is not installed.") from exc
    except (OSError, ValueError, RuntimeError) as exc:
        raise DocumentProcessingError("The document could not be read safely.") from exc
    cleaned = _normalise(text)
    if not cleaned:
        raise DocumentProcessingError("The document contains no extractable text.")
    return cleaned


def split_text(text: str, *, chunk_size: int = 1200, overlap: int = 180) -> list[str]:
    if chunk_size <= overlap or overlap < 0:
        raise ValueError("chunk_size must be greater than overlap")
    words = text.split()
    chunks: list[str] = []
    start = 0
    while start < len(words):
        end = min(len(words), start + chunk_size // 5)
        chunks.append(" ".join(words[start:end]))
        if end == len(words):
            break
        start = max(start + 1, end - overlap // 5)
    return [chunk for chunk in chunks if chunk]


def persist_extracted_text(material_id: int, text: str) -> Path:
    settings.processed_directory.mkdir(parents=True, exist_ok=True)
    destination = settings.processed_directory / f"material_{material_id}.txt"
    destination.write_text(text, encoding="utf-8")
    return destination
