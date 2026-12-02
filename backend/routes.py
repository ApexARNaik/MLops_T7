"""Authenticated StudySphere application routes."""
from __future__ import annotations

import json
import logging
import secrets
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from backend.auth import CurrentUser, create_token, hash_password, verify_password
from backend.config.integrations import settings
from backend.db import Conversation, LearningEvent, LearningProfile, Message, Quiz, QuizAttempt, StudyMaterial, StudyPlan, Summary, User, get_db
from backend.providers import exa, groq
from backend.providers.groq import ProviderNotConfigured, ProviderResponseError
from backend.schemas import ChatRequest, LoginRequest, PlanPatch, PlanProgress, ProfileFeedback, ProfilePatch, QuizGenerateRequest, QuizSubmitRequest, RegisterRequest, StudyPlanGenerateRequest, SummaryGenerateRequest
from backend.services.documents import DocumentProcessingError
from backend.services.retrieval import delete_material_index, ingest_material, search_materials

log = logging.getLogger("studysphere")
router = APIRouter(prefix="/api/v1")


def _profile(user: User, db: Session) -> LearningProfile:
    if user.profile is None:
        user.profile = LearningProfile(user_id=user.id, preferred_language="English")
        db.add(user.profile)
        db.commit()
        db.refresh(user.profile)
    return user.profile


def _profile_context(profile: LearningProfile) -> str:
    return json.dumps({"style": profile.preferred_explanation_style, "length": profile.preferred_answer_length, "language": profile.preferred_language, "preferences": profile.learning_preferences, "strengths": profile.strengths, "weaknesses": profile.weaknesses}, ensure_ascii=False)


_DOCUMENT_REFERENCE_TERMS = (
    "uploaded",
    "attached",
    "my notes",
    "my material",
    "my materials",
    "my document",
    "my documents",
    "my file",
    "my files",
    "lecture notes",
    "study material",
    "study materials",
    "pdf",
    "summarise my",
    "summarize my",
)


def _requires_material_context(message: str, material_ids: list[int]) -> bool:
    """Return whether the user explicitly asks for an uploaded-material answer."""
    if material_ids:
        return True
    normalized = " ".join(message.lower().split())
    return any(term in normalized for term in _DOCUMENT_REFERENCE_TERMS)


def _owned_material(db: Session, user_id: int, material_id: int) -> StudyMaterial:
    material = db.query(StudyMaterial).filter(StudyMaterial.id == material_id, StudyMaterial.user_id == user_id).first()
    if not material:
        raise HTTPException(status_code=404, detail="Study material not found.")
    return material


@router.post("/auth/register")
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    if db.query(User).filter((User.email == email) | (User.username == payload.username.strip())).first():
        raise HTTPException(status_code=409, detail="That username or email is already registered.")
    user = User(username=payload.username.strip(), email=email, password_hash=hash_password(payload.password))
    db.add(user)
    db.flush()
    user.profile = LearningProfile(user_id=user.id, preferred_language="English")
    db.commit()
    return {"access_token": create_token(user.id), "token_type": "bearer", "user": {"id": user.id, "username": user.username, "email": user.email}}


@router.post("/auth/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.strip().lower()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    return {"access_token": create_token(user.id), "token_type": "bearer", "user": {"id": user.id, "username": user.username, "email": user.email}}


@router.get("/integrations/status")
def integration_status():
    return {"integrations": settings.integration_status()}


@router.post("/assistant/chat")
def assistant_chat(payload: ChatRequest, user: CurrentUser, db: Session = Depends(get_db)):
    conversation = db.get(Conversation, payload.conversation_id) if payload.conversation_id else None
    if conversation and conversation.user_id != user.id:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    if conversation is None:
        conversation = Conversation(user_id=user.id, title=payload.message[:80])
        db.add(conversation)
        db.flush()
    profile = _profile(user, db)
    material_request = _requires_material_context(payload.message, payload.material_ids)
    should_search_materials = payload.source_mode in {"materials", "combined"} and (payload.source_mode == "combined" or material_request)
    material_sources = search_materials(db, user.id, payload.message, payload.material_ids or None) if should_search_materials else []
    external_sources: list[dict[str, str]] = []
    if payload.source_mode in {"web", "combined"} and (payload.source_mode == "web" or not material_sources):
        try:
            external_sources = exa.search(payload.message)
        except ProviderNotConfigured as exc:
            if payload.source_mode == "web":
                raise HTTPException(status_code=503, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=502, detail="Web research provider failed.") from exc
    context_parts = [f"Learning profile: {_profile_context(profile)}"]
    if material_sources:
        context_parts.append("Uploaded material evidence:\n" + "\n\n".join(item["text"] for item in material_sources))
    if external_sources:
        context_parts.append("External evidence:\n" + "\n\n".join(item["text"] for item in external_sources if item.get("text")))
    if payload.source_mode == "materials" and material_request and not material_sources:
        answer = "I could not find enough evidence in your uploaded materials to answer that reliably. Upload or select a relevant document, or switch to Web Research."
    else:
        history = [{"role": message.role, "content": message.content} for message in conversation.messages[-10:]]
        system = "You are StudySphere, an intelligent and approachable AI assistant and personalised learning companion. You help with academic learning, technical problems, general knowledge, career development, creative thinking, everyday questions, and casual conversations. Be conversational, clear, accurate, and useful; adapt explanations to the user's needs. Do not assume every question is academic or force document retrieval for ordinary conversations. Use uploaded-material evidence when the user explicitly asks about their materials, use external evidence when provided, be transparent about uncertainty, and never invent sources or document evidence. When a user asks a simple question, answer directly."
        messages = [{"role": "system", "content": system + "\n" + "\n".join(context_parts)}] + history + [{"role": "user", "content": payload.message}]
        try:
            answer = groq.chat(messages)
        except ProviderNotConfigured as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ProviderResponseError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=502, detail="AI provider failed to generate a response.") from exc
    db.add(Message(conversation_id=conversation.id, role="user", content=payload.message, sources=[]))
    db.add(Message(conversation_id=conversation.id, role="assistant", content=answer, sources=external_sources))
    db.add(LearningEvent(user_id=user.id, event_type="assistant_question", event_data={"source_mode": payload.source_mode}))
    db.commit()
    return {"conversation_id": conversation.id, "message": {"role": "assistant", "content": answer, "sources": external_sources}, "material_sources": material_sources}


@router.get("/assistant/conversations")
def conversations(user: CurrentUser, db: Session = Depends(get_db)):
    return {"conversations": [{"id": item.id, "title": item.title, "created_at": item.created_at.isoformat(), "updated_at": item.updated_at.isoformat()} for item in db.query(Conversation).filter(Conversation.user_id == user.id).order_by(Conversation.updated_at.desc()).all()]}


@router.get("/assistant/conversations/{conversation_id}")
def conversation_detail(conversation_id: int, user: CurrentUser, db: Session = Depends(get_db)):
    item = db.query(Conversation).filter(Conversation.id == conversation_id, Conversation.user_id == user.id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"id": item.id, "title": item.title, "messages": [{"role": message.role, "content": message.content, "sources": message.sources, "created_at": message.created_at.isoformat()} for message in item.messages]}


@router.delete("/assistant/conversations/{conversation_id}")
def delete_conversation(conversation_id: int, user: CurrentUser, db: Session = Depends(get_db)):
    item = db.query(Conversation).filter(Conversation.id == conversation_id, Conversation.user_id == user.id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    db.delete(item)
    db.commit()
    return {"status": "deleted"}


@router.post("/assistant/new-conversation")
def new_conversation(user: CurrentUser, db: Session = Depends(get_db)):
    item = Conversation(user_id=user.id, title="New conversation")
    db.add(item)
    db.commit()
    return {"conversation_id": item.id}


@router.post("/materials/upload")
def upload_material(user: CurrentUser, db: Session = Depends(get_db), file: UploadFile = File(...)):
    filename = Path(file.filename or "").name
    suffix = Path(filename).suffix.lower().lstrip(".")
    if not filename or suffix not in settings.allowed_upload_extensions:
        raise HTTPException(status_code=415, detail=f"Supported document types: {', '.join(sorted(settings.allowed_upload_extensions))}.")
    target = settings.upload_directory / f"user_{user.id}_{secrets.token_hex(12)}.{suffix}"
    size = 0
    with target.open("wb") as destination:
        while chunk := file.file.read(1024 * 1024):
            size += len(chunk)
            if size > settings.max_upload_size_mb * 1024 * 1024:
                target.unlink(missing_ok=True)
                raise HTTPException(status_code=413, detail="The uploaded file exceeds the configured size limit.")
            destination.write(chunk)
    material = StudyMaterial(user_id=user.id, filename=filename, file_type=suffix, storage_path=str(target), processing_status="Processing")
    db.add(material)
    db.commit()
    try:
        extracted = ingest_material(material.id, user.id, target, suffix, filename)
        material.extracted_text_reference = str(extracted)
        material.processing_status = "Ready"
    except DocumentProcessingError as exc:
        material.processing_status = "Failed"
        db.commit()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    db.commit()
    return {"id": material.id, "filename": filename, "file_type": suffix, "processing_status": material.processing_status, "created_at": material.created_at.isoformat()}


@router.get("/materials")
def list_materials(user: CurrentUser, db: Session = Depends(get_db)):
    return {"materials": [{"id": item.id, "filename": item.filename, "file_type": item.file_type, "processing_status": item.processing_status, "created_at": item.created_at.isoformat()} for item in db.query(StudyMaterial).filter(StudyMaterial.user_id == user.id).order_by(StudyMaterial.created_at.desc()).all()]}


@router.get("/materials/{material_id}")
def material_detail(material_id: int, user: CurrentUser, db: Session = Depends(get_db)):
    item = _owned_material(db, user.id, material_id)
    return {"id": item.id, "filename": item.filename, "file_type": item.file_type, "processing_status": item.processing_status, "created_at": item.created_at.isoformat()}


@router.delete("/materials/{material_id}")
def delete_material(material_id: int, user: CurrentUser, db: Session = Depends(get_db)):
    item = _owned_material(db, user.id, material_id)
    delete_material_index(item.id, user.id)
    Path(item.storage_path).unlink(missing_ok=True)
    db.delete(item)
    db.commit()
    return {"status": "deleted"}


@router.post("/materials/{material_id}/reprocess")
def reprocess_material(material_id: int, user: CurrentUser, db: Session = Depends(get_db)):
    item = _owned_material(db, user.id, material_id)
    try:
        item.processing_status = "Processing"
        db.commit()
        extracted = ingest_material(item.id, user.id, item.storage_path, item.file_type, item.filename)
        item.extracted_text_reference = str(extracted)
        item.processing_status = "Ready"
        db.commit()
    except DocumentProcessingError as exc:
        item.processing_status = "Failed"
        db.commit()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"id": item.id, "processing_status": item.processing_status}


@router.get("/learning-profile")
def get_profile(user: CurrentUser, db: Session = Depends(get_db)):
    profile = _profile(user, db)
    return {"profile": {"preferred_explanation_style": profile.preferred_explanation_style, "preferred_answer_length": profile.preferred_answer_length, "preferred_language": profile.preferred_language, "learning_preferences": profile.learning_preferences, "strengths": profile.strengths, "weaknesses": profile.weaknesses, "interests": profile.interests}}


@router.patch("/learning-profile")
def patch_profile(payload: ProfilePatch, user: CurrentUser, db: Session = Depends(get_db)):
    profile = _profile(user, db)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(profile, key, value)
    db.add(LearningEvent(user_id=user.id, event_type="profile_updated", event_data={"explicit": True}))
    db.commit()
    return get_profile(user, db)


@router.post("/learning-profile/feedback")
def profile_feedback(payload: ProfileFeedback, user: CurrentUser, db: Session = Depends(get_db)):
    profile = _profile(user, db)
    preferences = dict(profile.learning_preferences or {})
    observations = int(preferences.get("observation_count", 0)) + 1
    if payload.explicit or observations >= 3:
        preferences[payload.preference] = payload.value
    preferences["observation_count"] = observations
    profile.learning_preferences = preferences
    db.add(LearningEvent(user_id=user.id, event_type="profile_feedback", event_data={"preference": payload.preference, "explicit": payload.explicit}))
    db.commit()
    return get_profile(user, db)


@router.get("/learning-profile/history")
def profile_history(user: CurrentUser, db: Session = Depends(get_db)):
    events = db.query(LearningEvent).filter(LearningEvent.user_id == user.id).order_by(LearningEvent.created_at.desc()).limit(100).all()
    return {"events": [{"event_type": event.event_type, "event_data": event.event_data, "created_at": event.created_at.isoformat()} for event in events]}


@router.delete("/learning-profile/memory")
def clear_profile_memory(user: CurrentUser, db: Session = Depends(get_db)):
    profile = _profile(user, db)
    profile.learning_preferences = {}
    profile.strengths = []
    profile.weaknesses = []
    profile.interests = []
    db.add(LearningEvent(user_id=user.id, event_type="profile_memory_cleared", event_data={}))
    db.commit()
    return {"status": "memory_cleared"}
