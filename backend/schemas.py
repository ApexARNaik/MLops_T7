from __future__ import annotations

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=80)
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=8, max_length=200)


class LoginRequest(BaseModel):
    email: str
    password: str


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=20_000)
    conversation_id: int | None = None
    source_mode: Literal["materials", "web", "combined"] = "materials"
    material_ids: list[int] = Field(default_factory=list)


class ProfilePatch(BaseModel):
    preferred_explanation_style: str | None = Field(default=None, max_length=120)
    preferred_answer_length: str | None = Field(default=None, max_length=40)
    preferred_language: str | None = Field(default=None, max_length=40)
    learning_preferences: dict[str, Any] | None = None
    strengths: list[str] | None = None
    weaknesses: list[str] | None = None
    interests: list[str] | None = None


class ProfileFeedback(BaseModel):
    preference: str = Field(min_length=1, max_length=120)
    value: str = Field(min_length=1, max_length=255)
    explicit: bool = False


class QuizGenerateRequest(BaseModel):
    subject: str = Field(min_length=1, max_length=120)
    topic: str = Field(min_length=1, max_length=255)
    difficulty: Literal["Easy", "Medium", "Hard"] = "Medium"
    number_of_questions: int = Field(default=5, ge=1, le=30)
    question_types: list[str] = Field(default_factory=lambda: ["Multiple choice"])
    source_mode: Literal["materials", "web", "combined"] = "materials"
    material_id: int | None = None


class QuizSubmitRequest(BaseModel):
    answers: dict[str, Any]


class SummaryGenerateRequest(BaseModel):
    material_id: int | None = None
    subject: str | None = None
    topic: str | None = None
    length: Literal["Short", "Medium", "Long"] = "Medium"
    style: Literal["Concise", "Detailed", "Conceptual", "Exam-oriented", "Bullet-point revision notes"] = "Concise"


class StudyPlanGenerateRequest(BaseModel):
    subjects: list[str] = Field(min_length=1)
    topics: list[str] = Field(min_length=1)
    exam_date: date | None = None
    available_hours: float = Field(default=8, gt=0, le=168)
    session_duration_minutes: int = Field(default=50, ge=15, le=180)
    preferred_days: list[str] = Field(default_factory=list)
    preparation_level: str = "Building confidence"
    difficult_subjects: list[str] = Field(default_factory=list)


class PlanPatch(BaseModel):
    status: str | None = None
    plan_data: dict[str, Any] | None = None


class PlanProgress(BaseModel):
    task_id: str
    completed: bool


class MaterialResponse(BaseModel):
    id: int
    filename: str
    file_type: str
    processing_status: str
    created_at: str

    @classmethod
    def from_model(cls, material):
        return cls(id=material.id, filename=material.filename, file_type=material.file_type, processing_status=material.processing_status, created_at=material.created_at.isoformat())