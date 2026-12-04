import json
import sys
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from backend.config.integrations import settings
import backend.db as db_module
from backend.db import Base, StudyMaterial
from backend.providers import groq
import src.api.main as api


@pytest.fixture(autouse=True)
def isolated_database(tmp_path, monkeypatch):
    database_url = f"sqlite:///{tmp_path / 'study.db'}"
    monkeypatch.setattr(db_module, "engine", __import__("sqlalchemy").create_engine(database_url, connect_args={"check_same_thread": False}))
    monkeypatch.setattr("backend.db.SessionLocal", __import__("sqlalchemy.orm", fromlist=["sessionmaker"]).sessionmaker(bind=db_module.engine, autocommit=False, autoflush=False, expire_on_commit=False))
    Base.metadata.create_all(bind=db_module.engine)
    yield
    Base.metadata.drop_all(bind=db_module.engine)


def _use_temporary_document_storage(monkeypatch, tmp_path):
    test_settings = replace(
        settings,
        upload_directory=tmp_path / "uploads",
        processed_directory=tmp_path / "processed",
        vector_directory=tmp_path / "vectors",
    )
    test_settings.prepare_directories()
    monkeypatch.setattr("backend.routes.settings", test_settings)
    monkeypatch.setattr("backend.services.documents.settings", test_settings)
    monkeypatch.setattr("backend.services.retrieval.settings", test_settings)
    return test_settings


def test_register_login_and_profile_persist():
    with TestClient(api.app) as client:
        registered = client.post("/api/v1/auth/register", json={"username": "alice", "email": "alice@example.com", "password": "password-123"})
        assert registered.status_code == 200
        token = registered.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        updated = client.patch("/api/v1/learning-profile", headers=headers, json={"preferred_explanation_style": "Conceptual"})
        assert updated.status_code == 200
        assert updated.json()["profile"]["preferred_explanation_style"] == "Conceptual"
        listed = client.get("/api/v1/assistant/conversations", headers=headers)
        assert listed.status_code == 200


def test_groq_chat_extracts_visible_content_and_uses_configured_budget(monkeypatch):
    calls = []

    class FakeCompletions:
        def create(self, **kwargs):
            calls.append(kwargs)
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="Generated answer"))])

    class FakeGroq:
        def __init__(self, api_key):
            self.chat = SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setitem(sys.modules, "groq", SimpleNamespace(Groq=FakeGroq))
    monkeypatch.setattr(groq, "settings", replace(groq.settings, groq_api_key="test-key", groq_model="openai/gpt-oss-120b", groq_max_completion_tokens=4096))

    assert groq.chat([{"role": "user", "content": "Hello"}]) == "Generated answer"
    assert calls[0]["model"] == "openai/gpt-oss-120b"
    assert calls[0]["max_completion_tokens"] == 4096


def test_groq_chat_rejects_empty_visible_content(monkeypatch):
    class FakeCompletions:
        def create(self, **kwargs):
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="  "))])

    class FakeGroq:
        def __init__(self, api_key):
            self.chat = SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setitem(sys.modules, "groq", SimpleNamespace(Groq=FakeGroq))
    monkeypatch.setattr(groq, "settings", replace(groq.settings, groq_api_key="test-key"))

    with pytest.raises(groq.ProviderResponseError, match="empty response"):
        groq.chat([{"role": "user", "content": "Hello"}])


def test_missing_groq_is_honest(monkeypatch):
    monkeypatch.setattr(groq, "settings", replace(groq.settings, groq_api_key=""))
    with TestClient(api.app) as client:
        response = client.post("/api/v1/auth/register", json={"username": "bob", "email": "bob@example.com", "password": "password-123"})
        headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
        answer = client.post("/api/v1/assistant/chat", headers=headers, json={"message": "Explain vectors", "source_mode": "web"})
        assert answer.status_code == 503
        assert "not configured" in answer.json()["detail"].lower()


def test_material_upload_is_owned_and_persisted(tmp_path):
    with TestClient(api.app) as client:
        response = client.post("/api/v1/auth/register", json={"username": "carol", "email": "carol@example.com", "password": "password-123"})
        headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
        uploaded = client.post("/api/v1/materials/upload", headers=headers, files={"file": ("notes.txt", b"classification uses labeled data", "text/plain")})
        assert uploaded.status_code == 200
        assert uploaded.json()["processing_status"] == "Ready"
        materials = client.get("/api/v1/materials", headers=headers)
        assert materials.json()["materials"][0]["filename"] == "notes.txt"


def test_general_question_uses_groq_without_material_retrieval(monkeypatch):
    generated = []

    def fake_chat(messages):
        generated.append(messages)
        return "Hello! How can I help today?"

    monkeypatch.setattr("backend.routes.groq.chat", fake_chat)
    monkeypatch.setattr("backend.routes.search_materials", lambda *args, **kwargs: pytest.fail("general chat should not retrieve materials"))
    with TestClient(api.app) as client:
        response = client.post("/api/v1/auth/register", json={"username": "dana", "email": "dana@example.com", "password": "password-123"})
        headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
        answer = client.post("/api/v1/assistant/chat", headers=headers, json={"message": "Hey"})

    assert answer.status_code == 200
    assert answer.json()["message"]["content"] == "Hello! How can I help today?"
    assert generated
    assert "general knowledge" in generated[0][0]["content"]


def test_explicit_material_question_keeps_grounding(monkeypatch):
    monkeypatch.setattr("backend.routes.search_materials", lambda *args, **kwargs: [{"material_id": 1, "filename": "notes.txt", "text": "Uploaded notes evidence", "score": 1.0}])
    monkeypatch.setattr("backend.routes.groq.chat", lambda messages: "Grounded answer")
    with TestClient(api.app) as client:
        response = client.post("/api/v1/auth/register", json={"username": "erin", "email": "erin@example.com", "password": "password-123"})
        headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
        answer = client.post("/api/v1/assistant/chat", headers=headers, json={"message": "Summarise my uploaded notes"})

    assert answer.status_code == 200
    assert answer.json()["message"]["content"] == "Grounded answer"
    assert answer.json()["material_sources"][0]["text"] == "Uploaded notes evidence"


@pytest.mark.parametrize(
    ("length", "style"),
    [
        ("Medium", "Concise"),
        ("Short", "Detailed"),
        ("Long", "Exam-oriented"),
        ("Medium", "Conceptual"),
        ("Short", "Bullet-point revision notes"),
    ],
)
def test_summary_uses_selected_document_text_without_subject_filter(
    tmp_path, monkeypatch, caplog, length, style
):
    test_settings = _use_temporary_document_storage(monkeypatch, tmp_path)
    caplog.set_level("INFO", logger="api")
    source_text = (
        "Planning defines organizational goals and the actions used to achieve them. "
        "Clear plans provide direction, reduce uncertainty, and establish benchmarks."
    )
    provider_calls = []

    def fake_chat(messages, **kwargs):
        provider_calls.append((messages, kwargs))
        return json.dumps(
            {
                "title": "Planning Summary",
                "headings": [{"heading": "Purpose", "content": "Plans guide action."}],
                "key_definitions": ["Planning"],
                "key_concepts": ["Direction"],
                "revision_points": ["Set measurable goals."],
            }
        )

    monkeypatch.setattr("backend.routes_learning.groq.chat", fake_chat)
    with TestClient(api.app) as client:
        registered = client.post(
            "/api/v1/auth/register",
            json={"username": "summary-user", "email": "summary@example.com", "password": "password-123"},
        )
        headers = {"Authorization": f"Bearer {registered.json()['access_token']}"}
        uploaded = client.post(
            "/api/v1/materials/upload",
            headers=headers,
            files={"file": ("planning.txt", source_text.encode(), "text/plain")},
        )
        assert uploaded.status_code == 200
        material_id = uploaded.json()["id"]
        user_id = registered.json()["user"]["id"]

        index_path = test_settings.vector_directory / f"user_{user_id}_material_{material_id}.json"
        index_path.unlink()
        response = client.post(
            "/api/v1/summaries/generate",
            headers=headers,
            json={"material_id": material_id, "subject": "pome", "length": length, "style": style},
        )

    assert response.status_code == 200
    assert response.json()["title"] == "Planning Summary"
    assert len(provider_calls) == 1
    prompt = provider_calls[0][0][1]["content"]
    assert source_text in prompt
    assert "pome" in prompt
    assert f"{length} {style}" in prompt
    assert provider_calls[0][1]["max_tokens"] == 3000
    request_id = response.headers["x-request-id"]
    assert any(request_id in record.message for record in caplog.records)


def test_summary_reprocesses_original_when_extracted_text_is_missing(tmp_path, monkeypatch):
    _use_temporary_document_storage(monkeypatch, tmp_path)
    source_text = "A stored original document can be reprocessed into real extracted text."
    monkeypatch.setattr(
        "backend.routes_learning.groq.chat",
        lambda messages, **kwargs: json.dumps(
            {
                "title": "Reprocessed summary",
                "headings": [],
                "key_definitions": [],
                "key_concepts": [],
                "revision_points": [],
            }
        ),
    )
    with TestClient(api.app) as client:
        registered = client.post(
            "/api/v1/auth/register",
            json={"username": "reprocess-user", "email": "reprocess@example.com", "password": "password-123"},
        )
        headers = {"Authorization": f"Bearer {registered.json()['access_token']}"}
        uploaded = client.post(
            "/api/v1/materials/upload",
            headers=headers,
            files={"file": ("source.txt", source_text.encode(), "text/plain")},
        )
        material_id = uploaded.json()["id"]
        session = db_module.SessionLocal()
        try:
            material = session.query(StudyMaterial).filter(StudyMaterial.id == material_id).one()
            Path(material.extracted_text_reference).unlink()
            material.processing_status = "Failed"
            session.commit()
        finally:
            session.close()
        response = client.post(
            "/api/v1/summaries/generate",
            headers=headers,
            json={"material_id": material_id},
        )

    assert response.status_code == 200
    session = db_module.SessionLocal()
    try:
        material = session.query(StudyMaterial).filter(StudyMaterial.id == material_id).one()
        assert material.processing_status == "Ready"
        assert Path(material.extracted_text_reference).read_text(encoding="utf-8") == source_text
    finally:
        session.close()


def test_summary_rejects_missing_or_foreign_material(tmp_path, monkeypatch):
    _use_temporary_document_storage(monkeypatch, tmp_path)
    monkeypatch.setattr(
        "backend.routes_learning.groq.chat",
        lambda *args, **kwargs: pytest.fail("AI provider must not receive inaccessible material"),
    )
    with TestClient(api.app) as client:
        owner = client.post(
            "/api/v1/auth/register",
            json={"username": "material-owner", "email": "owner@example.com", "password": "password-123"},
        )
        owner_headers = {"Authorization": f"Bearer {owner.json()['access_token']}"}
        uploaded = client.post(
            "/api/v1/materials/upload",
            headers=owner_headers,
            files={"file": ("private.txt", b"Private document text.", "text/plain")},
        )
        other_user = client.post(
            "/api/v1/auth/register",
            json={"username": "other-user", "email": "other@example.com", "password": "password-123"},
        )
        other_headers = {"Authorization": f"Bearer {other_user.json()['access_token']}"}

        inaccessible = client.post(
            "/api/v1/summaries/generate",
            headers=other_headers,
            json={"material_id": uploaded.json()["id"]},
        )
        missing = client.post(
            "/api/v1/summaries/generate",
            headers=owner_headers,
            json={"material_id": 9999},
        )
        unselected = client.post(
            "/api/v1/summaries/generate",
            headers=owner_headers,
            json={},
        )

    assert inaccessible.status_code == 404
    assert missing.status_code == 404
    assert unselected.status_code == 422


def test_quiz_uses_selected_document_text_without_topic_or_index_match(tmp_path, monkeypatch):
    test_settings = _use_temporary_document_storage(monkeypatch, tmp_path)
    source_text = "A random forest combines predictions from multiple decision trees to improve classification accuracy."
    provider_calls = []

    def fake_chat(messages, **kwargs):
        provider_calls.append(messages)
        return json.dumps(
            {
                "questions": [
                    {
                        "id": "q1",
                        "type": "Multiple choice",
                        "question": "Which model combines predictions from multiple decision trees?",
                        "options": ["Random forest", "Linear regression", "K-means", "Naive Bayes"],
                        "answer": "Random forest",
                        "explanation": "The document states that a random forest combines decision-tree predictions.",
                    }
                ]
            }
        )

    monkeypatch.setattr("backend.routes_learning.groq.chat", fake_chat)
    monkeypatch.setattr(
        "backend.routes_learning.search_materials",
        lambda *args, **kwargs: pytest.fail("Selected-document quiz retrieval must not depend on indexed chunks"),
    )
    with TestClient(api.app) as client:
        registered = client.post(
            "/api/v1/auth/register",
            json={"username": "quiz-selected", "email": "quiz-selected@example.com", "password": "password-123"},
        )
        headers = {"Authorization": f"Bearer {registered.json()['access_token']}"}
        uploaded = client.post(
            "/api/v1/materials/upload",
            headers=headers,
            files={"file": ("notes.txt", source_text.encode(), "text/plain")},
        )
        assert uploaded.status_code == 200
        material_id = uploaded.json()["id"]
        user_id = registered.json()["user"]["id"]
        index_path = test_settings.vector_directory / f"user_{user_id}_material_{material_id}.json"
        index_path.unlink()

        generated = client.post(
            "/api/v1/quizzes/generate",
            headers=headers,
            json={
                "material_id": material_id,
                "subject": "unrelated subject",
                "topic": "unrelated topic",
                "source_mode": "materials",
            },
        )
        history = client.get("/api/v1/quizzes", headers=headers)

    assert generated.status_code == 200, generated.text
    assert len(provider_calls) == 1
    assert source_text in provider_calls[0][1]["content"]
    assert "unrelated topic" in provider_calls[0][1]["content"]
    assert history.status_code == 200
    assert len(history.json()["quizzes"]) == 1


def test_quiz_reprocesses_missing_extracted_text(tmp_path, monkeypatch):
    _use_temporary_document_storage(monkeypatch, tmp_path)
    source_text = "Reprocessing the original document restores the extracted text for quiz generation."
    provider_prompts = []
    monkeypatch.setattr(
        "backend.routes_learning.groq.chat",
        lambda messages, **kwargs: provider_prompts.append(messages[1]["content"])
        or json.dumps({"questions": [{"id": "q1", "question": "What restores extracted text?", "answer": "Reprocessing"}]}),
    )
    with TestClient(api.app) as client:
        registered = client.post(
            "/api/v1/auth/register",
            json={"username": "quiz-reprocess", "email": "quiz-reprocess@example.com", "password": "password-123"},
        )
        headers = {"Authorization": f"Bearer {registered.json()['access_token']}"}
        uploaded = client.post(
            "/api/v1/materials/upload",
            headers=headers,
            files={"file": ("source.txt", source_text.encode(), "text/plain")},
        )
        material_id = uploaded.json()["id"]
        session = db_module.SessionLocal()
        try:
            material = session.query(StudyMaterial).filter(StudyMaterial.id == material_id).one()
            Path(material.extracted_text_reference).unlink()
            material.processing_status = "Ready"
            session.commit()
        finally:
            session.close()

        generated = client.post(
            "/api/v1/quizzes/generate",
            headers=headers,
            json={"material_id": material_id, "subject": "unrelated", "topic": "absent"},
        )

    assert generated.status_code == 200, generated.text
    assert source_text in provider_prompts[0]
    session = db_module.SessionLocal()
    try:
        material = session.query(StudyMaterial).filter(StudyMaterial.id == material_id).one()
        assert material.processing_status == "Ready"
        assert Path(material.extracted_text_reference).read_text(encoding="utf-8") == source_text
    finally:
        session.close()


def test_quiz_rejects_unselected_inaccessible_and_processing_material(tmp_path, monkeypatch):
    _use_temporary_document_storage(monkeypatch, tmp_path)
    monkeypatch.setattr(
        "backend.routes_learning.groq.chat",
        lambda *args, **kwargs: pytest.fail("Provider must not receive invalid or processing material"),
    )
    with TestClient(api.app) as client:
        owner = client.post(
            "/api/v1/auth/register",
            json={"username": "quiz-owner-check", "email": "quiz-owner-check@example.com", "password": "password-123"},
        )
        owner_headers = {"Authorization": f"Bearer {owner.json()['access_token']}"}
        uploaded = client.post(
            "/api/v1/materials/upload",
            headers=owner_headers,
            files={"file": ("private.txt", b"Private source material for a quiz.", "text/plain")},
        )
        material_id = uploaded.json()["id"]
        other = client.post(
            "/api/v1/auth/register",
            json={"username": "quiz-other-check", "email": "quiz-other-check@example.com", "password": "password-123"},
        )
        other_headers = {"Authorization": f"Bearer {other.json()['access_token']}"}

        unselected = client.post(
            "/api/v1/quizzes/generate",
            headers=owner_headers,
            json={"subject": "Math", "topic": "Algebra"},
        )
        missing = client.post(
            "/api/v1/quizzes/generate",
            headers=owner_headers,
            json={"material_id": 9999, "subject": "Math", "topic": "Algebra"},
        )
        inaccessible = client.post(
            "/api/v1/quizzes/generate",
            headers=other_headers,
            json={"material_id": material_id, "subject": "Math", "topic": "Algebra"},
        )
        session = db_module.SessionLocal()
        try:
            material = session.query(StudyMaterial).filter(StudyMaterial.id == material_id).one()
            material.processing_status = "Processing"
            session.commit()
        finally:
            session.close()
        processing = client.post(
            "/api/v1/quizzes/generate",
            headers=owner_headers,
            json={"material_id": material_id, "subject": "Math", "topic": "Algebra"},
        )

    assert unselected.status_code == 422
    assert "Select an uploaded material" in unselected.json()["detail"]
    assert missing.status_code == 404
    assert inaccessible.status_code == 404
    assert processing.status_code == 422
    assert "still processing" in processing.json()["detail"]
