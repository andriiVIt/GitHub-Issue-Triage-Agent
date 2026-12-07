"""Compares agent results with the expected answers in eval/test_cases.json (deterministic, no LLM)."""
import json
from collections import Counter
from pathlib import Path

from pydantic import BaseModel

from triage_agent.config import PROJECT_ROOT
from triage_agent.runner import RunRecord
from triage_agent.tools.code_search import normalize_path

TEST_CASES_FILE = PROJECT_ROOT / "eval" / "test_cases.json"
PRIORITIES = ["P0", "P1", "P2", "P3"]

# Checks that decide whether a case passes. The others are reported, but are a matter of opinion.
CORE_CHECKS = ["run_succeeded", "files", "culprit", "required_labels", "priority_within_1",
               "low_confidence", "duplicate_decision"]
EXTRA_CHECKS = ["priority_exact", "no_unexpected_labels"]


class TestCase(BaseModel):
    id: str
    kind: str          # "triage" or "duplicate"
    issue: int
    description: str
    expect: dict


class CaseScore(BaseModel):
    case_id: str
    kind: str
    issue: int
    passed: bool
    checks: dict[str, bool]   # only the checks that apply to this case
    notes: list[str]          # what went wrong, in words


def load_test_cases(path: Path = TEST_CASES_FILE) -> list[TestCase]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return [TestCase(**case) for case in data["cases"]]


def question_for(case: TestCase) -> str:
    if case.kind == "triage":
        return f"Triage issue #{case.issue}."
    return (f"Is issue #{case.issue} a duplicate of an earlier issue? "
            "Compare symptoms, affected files and error messages before deciding.")


def _score_triage(expect: dict, out: dict, checks: dict[str, bool], notes: list[str]) -> None:
    files = [normalize_path(path) for path in out["likely_files"]]

    if "files_any" in expect:
        if expect["files_any"]:
            checks["files"] = any(path in files for path in expect["files_any"])
            if not checks["files"]:
                notes.append(f"expected one of {expect['files_any']} in likely_files, got {files}")
        else:
            checks["files"] = not files
            if files:
                notes.append(f"expected no likely_files, got {files}")

    if "culprit" in expect:
        culprit, expected = out.get("culprit"), expect["culprit"]
        if expected is None:
            checks["culprit"] = culprit is None
            if culprit:
                notes.append(f"expected no culprit, got {culprit['function']} in {culprit['file']}")
        else:
            checks["culprit"] = bool(culprit) and normalize_path(culprit["file"]) == expected["file"] \
                and culprit["function"] in expected["functions"]
            if not checks["culprit"]:
                got = f"{culprit['function']} in {normalize_path(culprit['file'])}" if culprit else "none"
                notes.append(f"expected culprit {expected['functions']} in {expected['file']}, got {got}")

    labels = set(out["labels"])
    if "required_labels" in expect:
        missing = set(expect["required_labels"]) - labels
        checks["required_labels"] = not missing
        if missing:
            notes.append(f"missing labels {sorted(missing)}")
        unexpected = labels - set(expect["required_labels"]) - set(expect.get("allowed_labels", []))
        checks["no_unexpected_labels"] = not unexpected
        if unexpected:
            notes.append(f"unexpected labels {sorted(unexpected)}")

    if "priority" in expect:
        distance = abs(PRIORITIES.index(out["priority"]) - PRIORITIES.index(expect["priority"]))
        checks["priority_exact"] = distance == 0
        checks["priority_within_1"] = distance <= 1
        if distance:
            notes.append(f"priority {out['priority']}, expected {expect['priority']}")

    if expect.get("low_confidence"):
        checks["low_confidence"] = out["confidence"] == "low"
        if not checks["low_confidence"]:
            notes.append(f"expected low confidence, got {out['confidence']}")


def score_case(case: TestCase, record: RunRecord | None) -> CaseScore:
    checks: dict[str, bool] = {"run_succeeded": bool(record and record.success)}
    notes: list[str] = []

    if record is None:
        notes.append("no run found")
    elif not record.success:
        notes.append(f"run failed: {record.error}")
    elif case.kind == "triage":
        _score_triage(case.expect, record.output, checks, notes)
    else:
        out = record.output
        checks["duplicate_decision"] = (out["is_duplicate"] == case.expect["is_duplicate"]
                                        and out["duplicate_of"] == case.expect["duplicate_of"])
        if not checks["duplicate_decision"]:
            notes.append(f"expected is_duplicate={case.expect['is_duplicate']}, duplicate_of={case.expect['duplicate_of']}; "
                         f"got is_duplicate={out['is_duplicate']}, duplicate_of={out['duplicate_of']}")

    passed = all(value for name, value in checks.items() if name in CORE_CHECKS)
    return CaseScore(case_id=case.id, kind=case.kind, issue=case.issue, passed=passed, checks=checks, notes=notes)


def summarize(scores: list[CaseScore], records: dict[str, RunRecord]) -> dict:
    """Aggregate metrics over all cases."""
    check_names = CORE_CHECKS + EXTRA_CHECKS
    accuracy = {}
    for name in check_names:
        values = [score.checks[name] for score in scores if name in score.checks]
        if values:
            accuracy[name] = {"passed": sum(values), "total": len(values)}

    runs = [record for record in records.values() if record is not None]
    successful = [record for record in runs if record.success]
    retry_causes = Counter(step.retry_cause for record in runs for step in record.steps if step.outcome == "retried")
    tool_usage = Counter(step.tool for record in runs for step in record.steps)
    # Priority rules (older logs have no applied_rules, so read them with .get)
    rules_fired = Counter(
        line.split(" (")[0]
        for record in successful
        for line in record.output.get("applied_rules") or []
        if not line.startswith("conflict:")
    )
    priority_rule_retries = sum(
        step.retry_cause == "model_retry"
        and ("requires at least" in step.result_preview or "allows at most" in step.result_preview)
        for record in runs for step in record.steps
    )

    def average(values: list[float]) -> float:
        return round(sum(values) / len(values), 1) if values else 0.0

    return {
        "cases": len(scores),
        "passed": sum(score.passed for score in scores),
        "check_accuracy": accuracy,
        "runs_succeeded": len(successful),
        "runs_with_extra_attempt": sum(record.attempts > 1 for record in runs),
        "avg_requests": average([record.requests or 0 for record in successful]),
        "avg_tool_calls": average([record.tool_calls or 0 for record in successful]),
        "avg_input_tokens": average([record.input_tokens or 0 for record in successful]),
        "avg_output_tokens": average([record.output_tokens or 0 for record in successful]),
        "avg_seconds": average([record.duration_seconds for record in successful]),
        "avg_evidence_items": average([len(record.output.get("evidence", [])) for record in successful]),
        "tool_errors": sum(step.outcome == "error" for record in runs for step in record.steps),
        "retries_by_cause": dict(retry_causes),
        "tool_usage": dict(tool_usage.most_common()),
        "rules_fired": dict(rules_fired.most_common()),
        "priority_rule_retries": priority_rule_retries,
    }
