"""Conversation and file persistence services."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from backend.db import Conversation, Message, StudyMaterial, User
from backend.config.integrations import settings


def create_conversation(db: Session, user_id: int, title: str = "New conversation") -> Conversation:
    """Create a new conversation."""
    conv = Conversation(user_id=user_id, title=title)
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv


def save_message(
    db: Session,
    conversation_id: int,
    role: str,
    content: str,
    sources: list[dict[str, Any]] | None = None,
    material_ids: list[int] | None = None,
) -> Message:
    """Save a message to conversation."""
    msg = Message(
        conversation_id=conversation_id,
        role=role,
        content=content,
        sources=sources or [],
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)
    return msg


def get_conversations(db: Session, user_id: int, limit: int = 50) -> list[dict[str, Any]]:
    """Get user's conversations, sorted by most recent."""
    convs = (
        db.query(Conversation)
        .filter(Conversation.user_id == user_id)
        .order_by(Conversation.updated_at.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": c.id,
            "title": c.title,
            "created_at": c.created_at.isoformat(),
            "updated_at": c.updated_at.isoformat(),
            "message_count": len(c.messages),
        }
        for c in convs
    ]


def get_conversation_messages(db: Session, conversation_id: int, user_id: int) -> list[dict[str, Any]]:
    """Get messages from a conversation with ownership check."""
    conv = db.query(Conversation).filter(
        Conversation.id == conversation_id,
        Conversation.user_id == user_id,
    ).first()

    if not conv:
        return []

    return [
        {
            "id": m.id,
            "role": m.role,
            "content": m.content,
            "sources": m.sources,
            "created_at": m.created_at.isoformat(),
        }
        for m in conv.messages
    ]


def update_conversation_title(db: Session, conversation_id: int, user_id: int, title: str) -> bool:
    """Update conversation title with ownership check."""
    conv = db.query(Conversation).filter(
        Conversation.id == conversation_id,
        Conversation.user_id == user_id,
    ).first()

    if not conv:
        return False

    conv.title = title
    conv.updated_at = datetime.now(timezone.utc)
    db.commit()
    return True


def delete_conversation(db: Session, conversation_id: int, user_id: int) -> bool:
    """Delete conversation with ownership check."""
    conv = db.query(Conversation).filter(
        Conversation.id == conversation_id,
        Conversation.user_id == user_id,
    ).first()

    if not conv:
        return False

    db.delete(conv)
    db.commit()
    return True


def search_conversations(db: Session, user_id: int, query: str) -> list[dict[str, Any]]:
    """Search conversations by title and messages."""
    convs = (
        db.query(Conversation)
        .filter(Conversation.user_id == user_id)
        .all()
    )

    results = []
    query_lower = query.lower()

    for conv in convs:
        # Search in title
        if query_lower in conv.title.lower():
            results.append({
                "id": conv.id,
                "title": conv.title,
                "match_type": "title",
                "created_at": conv.created_at.isoformat(),
                "updated_at": conv.updated_at.isoformat(),
            })
            continue

        # Search in messages
        for msg in conv.messages:
            if query_lower in msg.content.lower():
                results.append({
                    "id": conv.id,
                    "title": conv.title,
                    "match_type": "message",
                    "preview": msg.content[:100],
                    "created_at": conv.created_at.isoformat(),
                    "updated_at": conv.updated_at.isoformat(),
                })
                break

    return results


def save_file_metadata(
    db: Session,
    user_id: int,
    filename: str,
    file_type: str,
    storage_path: str,
) -> StudyMaterial:
    """Save file metadata to database."""
    settings.upload_directory.mkdir(parents=True, exist_ok=True)

    material = StudyMaterial(
        user_id=user_id,
        filename=filename,
        file_type=file_type,
        storage_path=storage_path,
        processing_status="Uploaded",
    )
    db.add(material)
    db.commit()
    db.refresh(material)
    return material


def get_user_files(db: Session, user_id: int) -> list[dict[str, Any]]:
    """Get user's uploaded files."""
    materials = (
        db.query(StudyMaterial)
        .filter(StudyMaterial.user_id == user_id)
        .order_by(StudyMaterial.created_at.desc())
        .all()
    )

    return [
        {
            "id": m.id,
            "filename": m.filename,
            "file_type": m.file_type,
            "processing_status": m.processing_status,
            "created_at": m.created_at.isoformat(),
            "size_bytes": Path(m.storage_path).stat().st_size if Path(m.storage_path).exists() else 0,
        }
        for m in materials
    ]


def search_files(db: Session, user_id: int, query: str) -> list[dict[str, Any]]:
    """Search files by filename."""
    materials = (
        db.query(StudyMaterial)
        .filter(StudyMaterial.user_id == user_id)
        .all()
    )

    query_lower = query.lower()
    results = []

    for m in materials:
        if query_lower in m.filename.lower():
            results.append({
                "id": m.id,
                "filename": m.filename,
                "file_type": m.file_type,
                "processing_status": m.processing_status,
                "created_at": m.created_at.isoformat(),
            })

    return results


def delete_file(db: Session, file_id: int, user_id: int) -> bool:
    """Delete file with ownership check."""
    material = db.query(StudyMaterial).filter(
        StudyMaterial.id == file_id,
        StudyMaterial.user_id == user_id,
    ).first()

    if not material:
        return False

    # Delete file from storage
    file_path = Path(material.storage_path)
    if file_path.exists():
        file_path.unlink()

    # Delete database record
    db.delete(material)
    db.commit()
    return True


def get_recent_conversations(db: Session, user_id: int, limit: int = 5) -> list[dict[str, Any]]:
    """Get recent conversations for sidebar."""
    convs = (
        db.query(Conversation)
        .filter(Conversation.user_id == user_id)
        .order_by(Conversation.updated_at.desc())
        .limit(limit)
        .all()
    )

    return [
        {
            "id": c.id,
            "title": c.title,
            "updated_at": c.updated_at.isoformat(),
        }
        for c in convs
    ]


def find_relevant_conversations(db: Session, user_id: int, query: str, limit: int = 3) -> list[dict[str, Any]]:
    """Find conversations relevant to a query."""
    convs = db.query(Conversation).filter(Conversation.user_id == user_id).all()

    results = []
    query_lower = query.lower()
    keywords = set(query_lower.split())

    for conv in convs:
        relevance_score = 0

        # Check title
        if query_lower in conv.title.lower():
            relevance_score += 10
        else:
            for keyword in keywords:
                if keyword in conv.title.lower():
                    relevance_score += 2

        # Check messages
        for msg in conv.messages:
            if query_lower in msg.content.lower():
                relevance_score += 5
            else:
                for keyword in keywords:
                    if keyword in msg.content.lower():
                        relevance_score += 1

        if relevance_score > 0:
            results.append((conv, relevance_score))

    # Sort by relevance
    results.sort(key=lambda x: x[1], reverse=True)

    return [
        {
            "id": c.id,
            "title": c.title,
            "relevance_score": score,
            "message_count": len(c.messages),
        }
        for c, score in results[:limit]
    ]
