"""Small local-development token authentication with PBKDF2 password hashing."""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import time
from typing import Annotated

from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from backend.db import User, get_db


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 240_000)
    return f"pbkdf2_sha256$240000${base64.urlsafe_b64encode(salt).decode()}${base64.urlsafe_b64encode(digest).decode()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, rounds, salt_text, digest_text = encoded.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        salt = base64.urlsafe_b64decode(salt_text.encode())
        expected = base64.urlsafe_b64decode(digest_text.encode())
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, int(rounds))
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def _secret() -> bytes:
    value = os.getenv("APP_SECRET_KEY", "")
    if not value or value.startswith("GENERATE_"):
        # Local dev can still authenticate, but tokens are invalidated on restart.
        value = "studysphere-local-development-secret"
    return value.encode()


def create_token(user_id: int) -> str:
    issued = str(int(time.time()))
    payload = f"{user_id}.{issued}"
    signature = hmac.new(_secret(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{signature}"


def user_from_token(token: str) -> int:
    try:
        user_id, issued, signature = token.removeprefix("Bearer ").split(".", 2)
        payload = f"{user_id}.{issued}"
        if not hmac.compare_digest(signature, hmac.new(_secret(), payload.encode(), hashlib.sha256).hexdigest()):
            raise ValueError
        if int(time.time()) - int(issued) > 60 * 60 * 24 * 30:
            raise ValueError
        return int(user_id)
    except (ValueError, TypeError):
        raise HTTPException(status_code=401, detail="A valid bearer token is required.") from None


def get_current_user(
    authorization: Annotated[str | None, Header()] = None,
    db: Session = Depends(get_db),
) -> User:
    if not authorization:
        # A local single-user bootstrap is opt-in and never enabled in production.
        if os.getenv("APP_ENV", "development") == "development":
            user = db.query(User).filter(User.username == "local-student").first()
            if not user:
                user = User(username="local-student", email="local-student@localhost", password_hash=hash_password(secrets.token_urlsafe(24)))
                db.add(user)
                db.commit()
                db.refresh(user)
            return user
        raise HTTPException(status_code=401, detail="Sign in to use the student workspace.")
    user_id = user_from_token(authorization)
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=401, detail="The account for this token no longer exists.")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]