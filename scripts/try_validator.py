"""Test the deterministic validators without calling the LLM or GitHub."""
from triage_agent.models import Evidence, TriageResult
from triage_agent.tools.github import GitHubError, Issue
from triage_agent.validators import evidence_problems, file_problems, label_problems

LABELS = ["bug", "enhancement", "question", "area: auth", "area: dashboard"]


def fake_issue_loader(number: int) -> Issue:
    """Stands in for github.get_issue, so this test needs no network."""
    if number != 1:
        raise GitHubError(f"Issue #{number} does not exist.")
    return Issue(
        number=1,
        title="Login fails after password reset",
        body="After resetting my password I log in with the new password.\n"
        "I get redirected to /dashboard, but the page stays blank.",
        state="open",
        labels=[],
        author="andriiVIt",
        created_at="2026-12-03T07:31:06Z",
        url="https://example.com",
        comments=[],
    )


def make_result(**changes) -> TriageResult:
    data = dict(
        issue_number=1,
        summary="Test",
        component="authentication",
        likely_files=["demo_app/auth/session.py"],
        labels=["bug", "area: auth"],
        priority="P1",
        questions_for_reporter=[],
        maintainer_reply="Test",
        evidence=[
            Evidence(source="issue #1", snippet="the page stays blank"),
            Evidence(source="demo_app/auth/session.py", line=22,
                     snippet='SESSIONS[token] = {"user_id": user_id, "session_version": user.session_version}'),
        ],
        confidence="high",
    )
    data.update(changes)
    return TriageResult(**data)


def check(name: str, problems: list[str], expect_problems: bool) -> None:
    ok = bool(problems) == expect_problems
    print(f"{'OK  ' if ok else 'FAIL'} {name}")
    for problem in problems:
        print("       ->", problem)


good = make_result()
check("valid answer: labels", label_problems(good, LABELS), expect_problems=False)
check("valid answer: files", file_problems(good), expect_problems=False)
check("valid answer: evidence", evidence_problems(good, fake_issue_loader), expect_problems=False)

check("invented label",
      label_problems(make_result(labels=["bug", "authentication-bug"]), LABELS), expect_problems=True)
check("invented file",
      file_problems(make_result(likely_files=["demo_app/auth/tokens.py"])), expect_problems=True)
check("file outside the code folder",
      file_problems(make_result(likely_files=["../.env"])), expect_problems=True)
check("quote that is not in the issue",
      evidence_problems(make_result(evidence=[Evidence(source="issue #1", snippet="a white screen appears")]),
                        fake_issue_loader), expect_problems=True)
check("evidence from an issue that does not exist",
      evidence_problems(make_result(evidence=[Evidence(source="issue #99", snippet="anything")]),
                        fake_issue_loader), expect_problems=True)
check("code quote with the wrong line number",
      evidence_problems(make_result(evidence=[Evidence(source="demo_app/reports/export.py", line=17,
                                                       snippet='unit_price = order["amount"] / order["quantity"]')]),
                        fake_issue_loader), expect_problems=True)
check("code quote with the 'N: ' prefix copied from read_file (allowed)",
      evidence_problems(make_result(evidence=[Evidence(source="demo_app/reports/export.py", line=7,
                                                       snippet='7:     unit_price = order["amount"] / order["quantity"]')]),
                        fake_issue_loader), expect_problems=False)
check("stack trace path for a file (allowed)",
      evidence_problems(make_result(evidence=[Evidence(source="/srv/app/demo_app/reports/filters.py", line=8,
                                                       snippet="return datetime.strptime(value, DATE_FORMAT)")]),
                        fake_issue_loader), expect_problems=False)
