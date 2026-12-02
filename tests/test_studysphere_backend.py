import json
import sys
from dataclasses import replace
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from backend.db import Base, SessionLocal, engine
from backend.providers import groq
import src.api.main as api


@pytest.fixture(autouse=True)
def isolated_database(tmp_path, monkeypatch):
    database_url = f"sqlite:///{tmp_path / 'study.db'}"
    monkeypatch.setattr("backend.db.engine", __import__("sqlalchemy").create_engine(database_url, connect_args={"check_same_thread": False}))
    monkeypatch.setattr("backend.db.SessionLocal", __import__("sqlalchemy.orm", fromlist=["sessionmaker"]).sessionmaker(bind=__import__("backend.db", fromlist=["engine"]).engine, autocommit=False, autoflush=False, expire_on_commit=False))
    Base.metadata.create_all(bind=__import__("backend.db", fromlist=["engine"]).engine)
    yield
    Base.metadata.drop_all(bind=__import__("backend.db", fromlist=["engine"]).engine)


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
