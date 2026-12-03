"""Conversation and file persistence routes."""
from __future__ import annotations

import secrets
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from backend.auth import CurrentUser
from backend.db import Conversation, Message, StudyMaterial, get_db
from backend.config.integrations import settings
from backend.services.persistence import (
    create_conversation,
    delete_conversation,
    delete_file,
    find_relevant_conversations,
    get_conversation_messages,
    get_conversations,
    get_recent_conversations,
    get_user_files,
    save_file_metadata,
    save_message,
    search_conversations,
    search_files,
    update_conversation_title,
)

router = APIRouter(prefix="/api/v1")


@router.post("/conversations/new")
def new_conversation(user: CurrentUser, db: Session = Depends(get_db)):
    """Create a new conversation."""
    conv = create_conversation(db, user.id)
    return {
        "id": conv.id,
        "title": conv.title,
        "created_at": conv.created_at.isoformat(),
    }


@router.get("/conversations")
def list_conversations(user: CurrentUser, db: Session = Depends(get_db)):
    """Get user's conversations."""
    convs = get_conversations(db, user.id)
    return {"conversations": convs}


@router.get("/conversations/recent")
def recent_conversations(user: CurrentUser, db: Session = Depends(get_db)):
    """Get recent conversations for sidebar."""
    convs = get_recent_conversations(db, user.id, limit=5)
    return {"conversations": convs}


@router.get("/conversations/{conversation_id}")
def get_conversation(conversation_id: int, user: CurrentUser, db: Session = Depends(get_db)):
    """Get a conversation with all messages."""
    conv = db.query(Conversation).filter(
        Conversation.id == conversation_id,
        Conversation.user_id == user.id,
    ).first()

    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")

    messages = get_conversation_messages(db, conversation_id, user.id)
    return {
        "id": conv.id,
        "title": conv.title,
        "created_at": conv.created_at.isoformat(),
        "updated_at": conv.updated_at.isoformat(),
        "messages": messages,
    }


@router.post("/conversations/{conversation_id}/message")
def add_message(
    conversation_id: int,
    payload: dict[str, Any],
    user: CurrentUser,
    db: Session = Depends(get_db),
):
    """Add a message to a conversation."""
    conv = db.query(Conversation).filter(
        Conversation.id == conversation_id,
        Conversation.user_id == user.id,
    ).first()

    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")

    msg = save_message(
        db,
        conversation_id,
        payload.get("role", "user"),
        payload.get("content", ""),
        payload.get("sources", []),
    )

    return {
        "id": msg.id,
        "role": msg.role,
        "content": msg.content,
        "created_at": msg.created_at.isoformat(),
    }


@router.patch("/conversations/{conversation_id}/title")
def rename_conversation(
    conversation_id: int,
    payload: dict[str, str],
    user: CurrentUser,
    db: Session = Depends(get_db),
):
    """Rename a conversation."""
    success = update_conversation_title(
        db,
        conversation_id,
        user.id,
        payload.get("title", "Untitled"),
    )

    if not success:
        raise HTTPException(status_code=404, detail="Conversation not found")

    return {"success": True}


@router.delete("/conversations/{conversation_id}")
def remove_conversation(conversation_id: int, user: CurrentUser, db: Session = Depends(get_db)):
    """Delete a conversation."""
    success = delete_conversation(db, conversation_id, user.id)

    if not success:
        raise HTTPException(status_code=404, detail="Conversation not found")

    return {"success": True}


@router.get("/conversations/search/{query}")
def search_convs(query: str, user: CurrentUser, db: Session = Depends(get_db)):
    """Search conversations."""
    results = search_conversations(db, user.id, query)
    return {"results": results}


@router.get("/conversations/relevant/{query}")
def find_relevant_convs(query: str, user: CurrentUser, db: Session = Depends(get_db)):
    """Find conversations relevant to a query."""
    results = find_relevant_conversations(db, user.id, query, limit=3)
    return {"results": results}


@router.post("/materials/upload")
async def upload_material(user: CurrentUser, db: Session = Depends(get_db), file: UploadFile = File(...)):
    """Upload a study material file."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided")

    # Validate file type
    allowed_exts = {".pdf", ".docx", ".pptx", ".txt", ".csv", ".png", ".jpg", ".jpeg"}
    file_ext = Path(file.filename).suffix.lower()
    if file_ext not in allowed_exts:
        raise HTTPException(status_code=415, detail=f"File type not supported: {file_ext}")

    # Save file
    settings.upload_directory.mkdir(parents=True, exist_ok=True)
    file_id = secrets.token_hex(8)
    storage_path = settings.upload_directory / f"user_{user.id}_{file_id}{file_ext}"

    try:
        content = file.file.read()
        if len(content) > 50 * 1024 * 1024:  # 50MB limit
            raise HTTPException(status_code=413, detail="File exceeds 50MB limit")

        storage_path.write_bytes(content)

        # Save metadata
        file_type = file_ext.lstrip(".").upper()
        material = save_file_metadata(db, user.id, file.filename, file_type, str(storage_path))

        return {
            "id": material.id,
            "filename": material.filename,
            "file_type": material.file_type,
            "processing_status": material.processing_status,
            "created_at": material.created_at.isoformat(),
        }
    except Exception as e:
        if storage_path.exists():
            storage_path.unlink()
        raise HTTPException(status_code=500, detail=f"Upload failed: {str(e)}")


@router.get("/materials")
def list_materials(user: CurrentUser, db: Session = Depends(get_db)):
    """Get user's uploaded files."""
    materials = get_user_files(db, user.id)
    return {"materials": materials}


@router.get("/materials/{file_id}")
def get_material_info(file_id: int, user: CurrentUser, db: Session = Depends(get_db)):
    """Get file metadata."""
    material = db.query(StudyMaterial).filter(
        StudyMaterial.id == file_id,
        StudyMaterial.user_id == user.id,
    ).first()

    if not material:
        raise HTTPException(status_code=404, detail="File not found")

    return {
        "id": material.id,
        "filename": material.filename,
        "file_type": material.file_type,
        "processing_status": material.processing_status,
        "created_at": material.created_at.isoformat(),
    }


@router.get("/materials/download/{file_id}")
def download_material(file_id: int, user: CurrentUser, db: Session = Depends(get_db)):
    """Download a file."""
    material = db.query(StudyMaterial).filter(
        StudyMaterial.id == file_id,
        StudyMaterial.user_id == user.id,
    ).first()

    if not material:
        raise HTTPException(status_code=404, detail="File not found")

    file_path = Path(material.storage_path)
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found on disk")

    return {
        "download_url": f"/api/v1/materials/{file_id}/download-link",
        "filename": material.filename,
    }


@router.delete("/materials/{file_id}")
def remove_material(file_id: int, user: CurrentUser, db: Session = Depends(get_db)):
    """Delete a file."""
    success = delete_file(db, file_id, user.id)

    if not success:
        raise HTTPException(status_code=404, detail="File not found")

    return {"success": True}


@router.get("/materials/search/{query}")
def search_mats(query: str, user: CurrentUser, db: Session = Depends(get_db)):
    """Search files by filename."""
    results = search_files(db, user.id, query)
    return {"results": results}
