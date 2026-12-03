"""Password reset flow: request a reset token, then set a new password."""
import secrets

from demo_app import db
from demo_app.auth.login import hash_password
from demo_app.auth.session import invalidate_user_sessions

RESET_TOKENS: dict[str, int] = {}


def request_reset(email: str) -> str | None:
    """Create a reset token. In a real app it would be sent by email."""
    user = db.find_user_by_email(email)
    if user is None:
        return None
    token = secrets.token_urlsafe(16)
    RESET_TOKENS[token] = user.id
    return token


def reset_password(token: str, new_password: str) -> bool:
    user_id = RESET_TOKENS.pop(token, None)
    if user_id is None:
        return False
    user = db.get_user(user_id)
    user.password_hash = hash_password(new_password)
    # Log the user out everywhere
    user.session_version += 1
    invalidate_user_sessions(user_id)
    return True
