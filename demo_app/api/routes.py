"""HTTP route handlers (framework-independent for this demo)."""
from demo_app.auth.login import login
from demo_app.auth.password_reset import request_reset, reset_password
from demo_app.dashboard.views import render_dashboard
from demo_app.reports.export import build_csv


def post_login(form: dict) -> dict:
    token = login(form["email"], form["password"])
    if token is None:
        return {"status": 401, "error": "Wrong email or password"}
    return {"status": 302, "location": "/dashboard", "token": token}


def post_reset_request(form: dict) -> dict:
    request_reset(form["email"])
    # Always the same answer, so attackers can't check which emails exist
    return {"status": 200, "message": "If the email exists, a reset link was sent"}


def post_reset(form: dict) -> dict:
    if not reset_password(form["token"], form["new_password"]):
        return {"status": 400, "error": "Invalid or expired reset link"}
    return {"status": 302, "location": "/login"}


def get_dashboard(token: str) -> dict:
    return {"status": 200, "body": render_dashboard(token)}


def get_export(user_id: int, query: dict) -> dict:
    csv = build_csv(user_id, query.get("from"), query.get("to"))
    return {"status": 200, "body": csv, "content_type": "text/csv"}
