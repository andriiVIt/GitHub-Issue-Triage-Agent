from pydantic_ai import ModelRetry

from triage_agent.agent import check_labels
from triage_agent.models import TriageResult


def make_result(labels: list[str]) -> TriageResult:
    return TriageResult(
        issue_number=1,
        summary="Test",
        component="authentication",
        labels=labels,
        priority="P1",
        questions_for_reporter=[],
        maintainer_reply="Test",
        confidence="high",
    )


# 1. Valid labels: should pass
check_labels(make_result(["bug"]))
print("OK: valid labels accepted")

# 2. Invented label: should be rejected
try:
    check_labels(make_result(["bug", "authentication-bug"]))
    print("FAIL: invalid label was accepted!")
except ModelRetry as e:
    print("OK: invalid label rejected ->", e)