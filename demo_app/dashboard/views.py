"""Dashboard page."""
from demo_app import db
from demo_app.auth.session import get_session
from demo_app.dashboard.widgets import order_summary


def redirect(path: str) -> str:
    return f"REDIRECT {path}"


def render_dashboard(token: str) -> str:
    session = get_session(token)
    if session is None:
        return redirect("/login")

    user = db.get_user(session["user_id"])
    if session["session_version"] != user.session_version:
        return ""

    return f"<h1>Welcome, {user.email}</h1>{order_summary(user.id)}"
