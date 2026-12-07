"""Test the deterministic validators without calling the LLM or GitHub."""
from triage_agent.models import Culprit, DuplicateResult, Evidence, Impact, TriageResult
from triage_agent.tools.github import GitHubError, Issue
from triage_agent.validators import (
    culprit_problems,
    duplicate_problems,
    evidence_problems,
    file_problems,
    impact_citation_problems,
    label_problems,
    reply_problems,
)

LABELS = ["bug", "enhancement", "question", "area: auth", "area: dashboard"]


FAKE_ISSUES = {
    1: ("Login fails after password reset",
        "After resetting my password I log in with the new password.\n"
        "I get redirected to /dashboard, but the page stays blank."),
    2: ("White screen on dashboard after changing my password",
        "I changed my password yesterday. Now when I log in I just see a white screen, nothing loads."),
    5: ("Dashboard is very slow when I have many orders",
        "The dashboard takes several seconds to load for our company account."),
}


def fake_issue_loader(number: int) -> Issue:
    """Stands in for github.get_issue, so this test needs no network."""
    if number not in FAKE_ISSUES:
        raise GitHubError(f"Issue #{number} does not exist.")
    title, body = FAKE_ISSUES[number]
    return Issue(
        number=number,
        title=title,
        body=body,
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
        culprit=Culprit(file="demo_app/auth/session.py", function="create_session", line=20),
        root_cause="Test",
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
        impact=Impact(users_affected="some", blocks_login=True, security_or_permissions=False,
                      data_loss_or_corruption=False, crashes=False, workaround_exists=False,
                      is_feature_request=False, is_question=False, cited={"blocks_login": [1]}),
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
check("valid answer: culprit", culprit_problems(good), expect_problems=False)
check("valid answer: evidence", evidence_problems(good, fake_issue_loader), expect_problems=False)


def with_impact(**changes) -> TriageResult:
    return make_result(impact=good.impact.model_copy(update=changes))


check("impact: true fact with a citation", impact_citation_problems(good), expect_problems=False)
check("impact: true fact without citation", impact_citation_problems(with_impact(cited={})), expect_problems=True)
check("impact: users_affected=all without citation",
      impact_citation_problems(with_impact(users_affected="all")), expect_problems=True)
check("impact: citation index out of range",
      impact_citation_problems(with_impact(cited={"blocks_login": [9]})), expect_problems=True)
check("impact: citation index 0",
      impact_citation_problems(with_impact(cited={"blocks_login": [0]})), expect_problems=True)
check("impact: unknown fact name in cited",
      impact_citation_problems(with_impact(cited={"blocks_login": [1], "is_urgent": [1]})), expect_problems=True)
check("impact: workaround_exists=true also needs a citation (it lowers the priority)",
      impact_citation_problems(with_impact(workaround_exists=True)), expect_problems=True)
check("impact: two true facts, only one cited",
      impact_citation_problems(with_impact(crashes=True)), expect_problems=True)
check("impact: two true facts, both cited (same evidence item is fine)",
      impact_citation_problems(with_impact(crashes=True, cited={"blocks_login": [1], "crashes": [1]})),
      expect_problems=False)
check("impact: users_affected=one needs no citation",
      impact_citation_problems(with_impact(users_affected="one")), expect_problems=False)
check("impact: false facts need no citation",
      impact_citation_problems(with_impact(blocks_login=False, cited={})), expect_problems=False)

check("reply that @-mentions a user",
      reply_problems(make_result(maintainer_reply="Hi @andriiVIt, thanks!")), expect_problems=True)
check("reply with an e-mail address (allowed, not a mention)",
      reply_problems(make_result(maintainer_reply="Write to support@example.com")), expect_problems=False)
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
check("no culprit (allowed, e.g. a feature request)",
      culprit_problems(make_result(culprit=None)), expect_problems=False)
check("culprit function that does not exist in the file",
      culprit_problems(make_result(culprit=Culprit(file="demo_app/reports/export.py", function="export_excel", line=7))),
      expect_problems=True)
check("culprit function that exists, but in another file",
      culprit_problems(make_result(culprit=Culprit(file="demo_app/reports/export.py", function="parse_date", line=8))),
      expect_problems=True)
check("culprit line that does not exist",
      culprit_problems(make_result(culprit=Culprit(file="demo_app/reports/export.py", function="format_row", line=99))),
      expect_problems=True)
check("culprit with a stack trace path (allowed)",
      culprit_problems(make_result(culprit=Culprit(file="/srv/app/demo_app/reports/filters.py", function="parse_date", line=8))),
      expect_problems=False)


# ---------- Duplicate decisions ----------

def make_duplicate(**changes) -> DuplicateResult:
    data = dict(
        issue_number=2, is_duplicate=True, duplicate_of=1, related_issues=[5], candidates_checked=[1, 5],
        symptoms_comparison="t", code_comparison="t", error_comparison="none", reasoning="t",
        evidence=[Evidence(source="issue #2", snippet="I just see a white screen"),
                  Evidence(source="issue #1", snippet="the page stays blank")],
        confidence="high",
    )
    data.update(changes)
    return DuplicateResult(**data)


check("valid duplicate decision",
      duplicate_problems(make_duplicate(), fake_issue_loader) + evidence_problems(make_duplicate(), fake_issue_loader),
      expect_problems=False)
check("valid 'not a duplicate' decision",
      duplicate_problems(make_duplicate(issue_number=5, is_duplicate=False, duplicate_of=None,
                                        related_issues=[1, 2], candidates_checked=[1, 2], evidence=[]),
                         fake_issue_loader), expect_problems=False)
check("is_duplicate=true without duplicate_of",
      duplicate_problems(make_duplicate(duplicate_of=None), fake_issue_loader), expect_problems=True)
check("duplicate of a NEWER issue",
      duplicate_problems(make_duplicate(issue_number=1, duplicate_of=2, candidates_checked=[2]), fake_issue_loader),
      expect_problems=True)
check("duplicate of an issue it never read",
      duplicate_problems(make_duplicate(candidates_checked=[5]), fake_issue_loader), expect_problems=True)
check("duplicate of an issue that does not exist",
      duplicate_problems(make_duplicate(issue_number=50, duplicate_of=40, candidates_checked=[40]), fake_issue_loader),
      expect_problems=True)
check("duplicate without quotes from the other issue",
      duplicate_problems(make_duplicate(evidence=[Evidence(source="issue #2", snippet="white screen")]),
                         fake_issue_loader), expect_problems=True)
