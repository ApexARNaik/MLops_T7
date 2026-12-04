"""Quiz, summary, and study-plan routes."""
from __future__ import annotations

import json
from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.auth import CurrentUser
from backend.db import LearningEvent, Quiz, QuizAttempt, StudyMaterial, StudyPlan, Summary, User, get_db
from backend.providers import groq
from backend.providers.groq import ProviderNotConfigured, ProviderResponseError
from backend.routes import _owned_material, _profile, _profile_context
from backend.schemas import PlanPatch, PlanProgress, QuizGenerateRequest, QuizSubmitRequest, StudyPlanGenerateRequest, SummaryGenerateRequest
from backend.services.documents import DocumentProcessingError
from backend.services.retrieval import load_material_text, search_materials

router = APIRouter(prefix="/api/v1")


def _evidence(db: Session, user_id: int, query: str, material_id: int | None, source_mode: str) -> str:
    chunks = search_materials(db, user_id, query, [material_id] if material_id else None)
    if not chunks and source_mode == "materials":
        raise HTTPException(status_code=422, detail="No relevant uploaded material was found.")
    return "\n\n".join(item["text"] for item in chunks)


def _ai_or_503(messages: list[dict[str, str]], purpose: str) -> str:
    try:
        return groq.chat(messages, max_tokens=3000)
    except ProviderNotConfigured as exc:
        raise HTTPException(status_code=503, detail=f"{purpose} unavailable: {exc}") from exc
    except ProviderResponseError as exc:
        raise HTTPException(status_code=502, detail=f"{purpose} unavailable: {exc}") from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"{purpose} provider failed.") from exc


@router.post("/quizzes/generate")
def generate_quiz(payload: QuizGenerateRequest, user: CurrentUser, db: Session = Depends(get_db)):
    if payload.source_mode == "materials":
        if payload.material_id is None:
            raise HTTPException(status_code=422, detail="Select an uploaded material before generating a quiz.")
        material = _owned_material(db, user.id, payload.material_id)
        if material.processing_status == "Processing":
            raise HTTPException(status_code=422, detail="The selected material is still processing.")
        try:
            evidence = load_material_text(db, material)
        except DocumentProcessingError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    else:
        evidence = _evidence(db, user.id, f"{payload.subject} {payload.topic}", payload.material_id, payload.source_mode)
    prompt = f"Create exactly {payload.number_of_questions} quiz questions as JSON with a questions array. Each item needs id, type, question, options (array or []), answer, explanation, topic. Types allowed: {payload.question_types}. Difficulty: {payload.difficulty}. Subject: {payload.subject}; topic: {payload.topic}. Evidence: {evidence}"
    raw = _ai_or_503([{"role": "system", "content": "Return valid JSON only. Do not add facts not supported by the evidence."}, {"role": "user", "content": prompt}], "Quiz generation")
    try:
        questions = json.loads(raw).get("questions", [])
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=502, detail="Quiz provider returned invalid structured data.") from exc
    if not isinstance(questions, list) or not questions:
        raise HTTPException(status_code=502, detail="Quiz provider returned no questions.")
    quiz = Quiz(user_id=user.id, material_id=payload.material_id, title=f"{payload.subject}: {payload.topic}", subject=payload.subject, questions=questions)
    db.add(quiz)
    db.flush()
    db.add(LearningEvent(user_id=user.id, event_type="quiz_generated", event_data={"quiz_id": quiz.id, "topic": payload.topic}))
    db.commit()
    db.refresh(quiz)
    return {"id": quiz.id, "title": quiz.title, "subject": quiz.subject, "questions": [{k: v for k, v in item.items() if k != "answer"} for item in questions]}


@router.get("/quizzes")
def list_quizzes(user: CurrentUser, db: Session = Depends(get_db)):
    return {"quizzes": [{"id": item.id, "title": item.title, "subject": item.subject, "created_at": item.created_at.isoformat(), "question_count": len(item.questions)} for item in db.query(Quiz).filter(Quiz.user_id == user.id).order_by(Quiz.created_at.desc()).all()]}


@router.get("/quizzes/{quiz_id}")
def get_quiz(quiz_id: int, user: CurrentUser, db: Session = Depends(get_db)):
    quiz = db.query(Quiz).filter(Quiz.id == quiz_id, Quiz.user_id == user.id).first()
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found.")
    return {"id": quiz.id, "title": quiz.title, "subject": quiz.subject, "questions": [{k: v for k, v in item.items() if k != "answer"} for item in quiz.questions]}


@router.post("/quizzes/{quiz_id}/submit")
def submit_quiz(quiz_id: int, payload: QuizSubmitRequest, user: CurrentUser, db: Session = Depends(get_db)):
    quiz = db.query(Quiz).filter(Quiz.id == quiz_id, Quiz.user_id == user.id).first()
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found.")
    feedback = []
    correct = 0
    for question in quiz.questions:
        expected = question.get("answer")
        actual = payload.answers.get(str(question.get("id")))
        is_correct = str(actual).strip().lower() == str(expected).strip().lower() if actual is not None else False
        correct += int(is_correct)
        feedback.append({"id": question.get("id"), "correct": is_correct, "correct_answer": expected, "explanation": question.get("explanation", "")})
    score = round(correct / len(quiz.questions) * 100, 2) if quiz.questions else 0
    attempt = QuizAttempt(quiz_id=quiz.id, user_id=user.id, answers=payload.answers, score=score, feedback={"items": feedback})
    db.add(attempt)
    db.add(LearningEvent(user_id=user.id, event_type="quiz_completed", event_data={"quiz_id": quiz.id, "score": score}))
    db.commit()
    return {"attempt_id": attempt.id, "score": score, "correct": correct, "total": len(quiz.questions), "feedback": feedback}


@router.get("/quizzes/{quiz_id}/results")
def quiz_results(quiz_id: int, user: CurrentUser, db: Session = Depends(get_db)):
    quiz = db.query(Quiz).filter(Quiz.id == quiz_id, Quiz.user_id == user.id).first()
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found.")
    attempts = db.query(QuizAttempt).filter(QuizAttempt.quiz_id == quiz.id, QuizAttempt.user_id == user.id).order_by(QuizAttempt.completed_at.desc()).all()
    return {"results": [{"id": item.id, "score": item.score, "answers": item.answers, "feedback": item.feedback, "completed_at": item.completed_at.isoformat()} for item in attempts]}


@router.post("/summaries/generate")
def generate_summary(payload: SummaryGenerateRequest, user: CurrentUser, db: Session = Depends(get_db)):
    if payload.material_id is None:
        raise HTTPException(status_code=422, detail="Select an uploaded material before generating a summary.")
    material = _owned_material(db, user.id, payload.material_id)
    try:
        evidence = load_material_text(db, material)
    except DocumentProcessingError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    subject_guidance = (
        f" The user supplied {payload.subject!r} as an optional subject label; "
        "do not filter the document by it or invent content if it does not match."
        if payload.subject
        else ""
    )
    prompt = (
        f"Create a {payload.length} {payload.style} study summary from the selected document."
        f"{subject_guidance} Return JSON with title, headings (array of objects with heading "
        "and content), key_definitions (array), key_concepts (array), revision_points (array). "
        f"Use only this document as evidence:\n{evidence}"
    )
    raw = _ai_or_503([{"role": "system", "content": "Return valid JSON only and do not invent evidence."}, {"role": "user", "content": prompt}], "Summary generation")
    try:
        content = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=502, detail="Summary provider returned invalid structured data.") from exc
    summary = Summary(user_id=user.id, material_id=payload.material_id, title=content.get("title", payload.topic or "Study summary"), content=content)
    db.add(summary)
    db.add(LearningEvent(user_id=user.id, event_type="summary_generated", event_data={"material_id": payload.material_id}))
    db.commit()
    db.refresh(summary)
    return {"id": summary.id, "title": summary.title, "content": summary.content, "created_at": summary.created_at.isoformat()}


@router.get("/summaries")
def list_summaries(user: CurrentUser, db: Session = Depends(get_db)):
    return {"summaries": [{"id": item.id, "title": item.title, "content": item.content, "created_at": item.created_at.isoformat()} for item in db.query(Summary).filter(Summary.user_id == user.id).order_by(Summary.created_at.desc()).all()]}


@router.get("/summaries/{summary_id}")
def get_summary(summary_id: int, user: CurrentUser, db: Session = Depends(get_db)):
    item = db.query(Summary).filter(Summary.id == summary_id, Summary.user_id == user.id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Summary not found.")
    return {"id": item.id, "title": item.title, "content": item.content, "created_at": item.created_at.isoformat()}


@router.post("/study-plans/generate")
def generate_plan(payload: StudyPlanGenerateRequest, user: CurrentUser, db: Session = Depends(get_db)):
    profile = _profile(user, db)
    prompt = f"Create a practical study plan JSON with a tasks array. Inputs: subjects={payload.subjects}, topics={payload.topics}, exam_date={payload.exam_date}, hours={payload.available_hours}, session_minutes={payload.session_duration_minutes}, preferred_days={payload.preferred_days}, level={payload.preparation_level}, difficult_subjects={payload.difficult_subjects}, profile={_profile_context(profile)}. Each task needs id, date, subject, topic, duration_minutes, type, completed=false. Do not add unsupported claims."
    raw = _ai_or_503([{"role": "system", "content": "Return valid JSON only."}, {"role": "user", "content": prompt}], "Study plan generation")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=502, detail="Study plan provider returned invalid structured data.") from exc
    today = date.today()
    plan = StudyPlan(user_id=user.id, subject=", ".join(payload.subjects), plan_data=data, start_date=today.isoformat(), end_date=(payload.exam_date or today + timedelta(days=7)).isoformat(), status="active")
    db.add(plan)
    db.add(LearningEvent(user_id=user.id, event_type="study_plan_generated", event_data={"subjects": payload.subjects}))
    db.commit()
    db.refresh(plan)
    return {"id": plan.id, "subject": plan.subject, "plan_data": plan.plan_data, "start_date": plan.start_date, "end_date": plan.end_date, "status": plan.status}


@router.get("/study-plans")
def list_plans(user: CurrentUser, db: Session = Depends(get_db)):
    return {"plans": [{"id": item.id, "subject": item.subject, "plan_data": item.plan_data, "start_date": item.start_date, "end_date": item.end_date, "status": item.status} for item in db.query(StudyPlan).filter(StudyPlan.user_id == user.id).order_by(StudyPlan.created_at.desc()).all()]}


@router.get("/study-plans/{plan_id}")
def get_plan(plan_id: int, user: CurrentUser, db: Session = Depends(get_db)):
    item = db.query(StudyPlan).filter(StudyPlan.id == plan_id, StudyPlan.user_id == user.id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Study plan not found.")
    return {"id": item.id, "subject": item.subject, "plan_data": item.plan_data, "start_date": item.start_date, "end_date": item.end_date, "status": item.status}


@router.patch("/study-plans/{plan_id}")
def patch_plan(plan_id: int, payload: PlanPatch, user: CurrentUser, db: Session = Depends(get_db)):
    item = db.query(StudyPlan).filter(StudyPlan.id == plan_id, StudyPlan.user_id == user.id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Study plan not found.")
    if payload.status is not None:
        item.status = payload.status
    if payload.plan_data is not None:
        item.plan_data = payload.plan_data
    db.commit()
    return get_plan(plan_id, user, db)


@router.post("/study-plans/{plan_id}/progress")
def plan_progress(plan_id: int, payload: PlanProgress, user: CurrentUser, db: Session = Depends(get_db)):
    item = db.query(StudyPlan).filter(StudyPlan.id == plan_id, StudyPlan.user_id == user.id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Study plan not found.")
    data = dict(item.plan_data or {})
    for task in data.get("tasks", []):
        if str(task.get("id")) == payload.task_id:
            task["completed"] = payload.completed
            break
    else:
        raise HTTPException(status_code=404, detail="Study task not found.")
    item.plan_data = data
    db.add(LearningEvent(user_id=user.id, event_type="study_task_updated", event_data={"plan_id": plan_id, "task_id": payload.task_id, "completed": payload.completed}))
    db.commit()
    return get_plan(plan_id, user, db)
