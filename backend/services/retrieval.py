"""Persistent, local TF-IDF retrieval for owned study materials."""
from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from backend.config.integrations import settings
from backend.db import StudyMaterial
from backend.services.documents import (
    DocumentProcessingError,
    extract_text,
    persist_extracted_text,
    split_text,
)


def _index_path(user_id: int, material_id: int) -> Path:
    settings.vector_directory.mkdir(parents=True, exist_ok=True)
    return settings.vector_directory / f"user_{user_id}_material_{material_id}.json"


def _tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]{2,}", text.lower())


def ingest_material(material_id: int, user_id: int, source_path: str | Path, file_type: str, filename: str) -> Path:
    text = extract_text(source_path, file_type)
    extracted_path = persist_extracted_text(material_id, text)
    payload = {"material_id": material_id, "user_id": user_id, "filename": filename, "chunks": split_text(text)}
    index_path = _index_path(user_id, material_id)
    index_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return extracted_path


def load_material_text(db: Session, material: StudyMaterial) -> str:
    """Load extracted content directly, reprocessing the original when needed."""
    reference = Path(material.extracted_text_reference) if material.extracted_text_reference else None
    text = ""
    if reference and reference.is_file():
        try:
            text = reference.read_text(encoding="utf-8", errors="replace").strip()
        except OSError as exc:
            raise DocumentProcessingError("The stored extracted text could not be read.") from exc

    if text:
        if material.processing_status != "Ready":
            material.processing_status = "Ready"
            db.commit()
        return text

    source_path = Path(material.storage_path)
    if not source_path.is_file():
        material.processing_status = "Failed"
        db.commit()
        raise DocumentProcessingError("Extracted text is unavailable and the original document is missing.")

    material.processing_status = "Processing"
    db.commit()
    try:
        text = extract_text(source_path, material.file_type)
        reference = persist_extracted_text(material.id, text)
    except DocumentProcessingError:
        material.processing_status = "Failed"
        db.commit()
        raise
    except OSError as exc:
        material.processing_status = "Failed"
        db.commit()
        raise DocumentProcessingError("The original document could not be reprocessed.") from exc

    material.extracted_text_reference = str(reference)
    material.processing_status = "Ready"
    db.commit()
    return text


def delete_material_index(material_id: int, user_id: int) -> None:
    path = _index_path(user_id, material_id)
    if path.exists():
        path.unlink()
    extracted = settings.processed_directory / f"material_{material_id}.txt"
    if extracted.exists():
        extracted.unlink()


def search_materials(db: Session, user_id: int, query: str, material_ids: list[int] | None = None, limit: int = 5) -> list[dict[str, Any]]:
    requested = set(material_ids or [])
    query_terms = set(_tokens(query))
    if not query_terms:
        return []
    materials = db.query(StudyMaterial).filter(StudyMaterial.user_id == user_id, StudyMaterial.processing_status == "Ready").all()
    ranked: list[dict[str, Any]] = []
    for material in materials:
        if requested and material.id not in requested:
            continue
        path = _index_path(user_id, material.id)
        if not path.is_file():
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        for chunk in payload.get("chunks", []):
            terms = _tokens(chunk)
            if not terms:
                continue
            overlap = len(query_terms.intersection(terms))
            score = overlap / math.sqrt(len(query_terms) * len(set(terms))) if overlap else 0.0
            if score:
                ranked.append({"material_id": material.id, "filename": material.filename, "text": chunk, "score": round(score, 4)})
    ranked.sort(key=lambda item: item["score"], reverse=True)
    return ranked[: max(1, min(limit, 20))]
