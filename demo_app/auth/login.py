"""Email + password login."""
from demo_app import db
from demo_app.auth.session import create_session


def hash_password(password: str) -> str:
    # Simplified for the demo. A real app would use bcrypt or argon2.
    return "hash:" + password


def login(email: str, password: str) -> str | None:
    """Return a session token, or None if the credentials are wrong."""
    user = db.find_user_by_email(email)
    if user is None or user.password_hash != hash_password(password):
        return None
    return create_session(user.id)
