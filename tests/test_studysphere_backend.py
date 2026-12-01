import json
from dataclasses import replace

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
