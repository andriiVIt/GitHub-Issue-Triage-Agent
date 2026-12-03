"""Server-side session handling."""
import secrets
from dataclasses import replace

from demo_app import db

SESSIONS: dict[str, dict] = {}

# Small cache so we don't hit the database on every login
_user_cache: dict[int, db.User] = {}


def _cached_user(user_id: int) -> db.User:
    if user_id not in _user_cache:
        _user_cache[user_id] = replace(db.get_user(user_id))
    return _user_cache[user_id]


def create_session(user_id: int) -> str:
    user = _cached_user(user_id)
    token = secrets.token_hex(16)
    SESSIONS[token] = {"user_id": user_id, "session_version": user.session_version}
    return token


def get_session(token: str) -> dict | None:
    return SESSIONS.get(token)


def invalidate_user_sessions(user_id: int) -> None:
    for token in [t for t, s in SESSIONS.items() if s["user_id"] == user_id]:
        del SESSIONS[token]
