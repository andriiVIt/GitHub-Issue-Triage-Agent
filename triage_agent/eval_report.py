"""Markdown reports of an evaluation run (deterministic, no LLM).

- summary.md:   pass/fail per case, accuracy per check, cost and failure statistics
- use_cases.md: every test case with its input prompt and the agent's final output (hand-in file)
"""
import json

from triage_agent.runner import RunRecord
from triage_agent.scoring import CORE_CHECKS, EXTRA_CHECKS, CaseScore, TestCase

CHECK_DESCRIPTIONS = {
    "run_succeeded": "the run finished with a valid, validated answer",
    "files": "likely_files contains an expected file (or is empty when no code is involved)",
    "culprit": "culprit file and function match (or no culprit when none is expected)",
    "required_labels": "all required labels suggested",
    "priority_within_1": "priority at most one level from the expected one",
    "low_confidence": "confidence is 'low' when the issue has too little information",
    "duplicate_decision": "is_duplicate and duplicate_of match",
    "priority_exact": "priority exactly as expected",
    "no_unexpected_labels": "no labels outside the required + allowed lists",
}


def _mark(value: bool | None) -> str:
    return "-" if value is None else ("✅" if value else "❌")


def summary_markdown(title: str, cases: list[TestCase], scores: list[CaseScore], summary: dict) -> str:
    lines = [
        f"# {title}",
        "",
        f"**{summary['passed']} of {summary['cases']} test cases passed** "
        f"(a case passes when all its core checks pass).",
        "",
        "## Results per test case",
        "",
        "| Case | Issue | Result | " + " | ".join(CORE_CHECKS + EXTRA_CHECKS) + " | Notes |",
        "|---|---|---|" + "---|" * len(CORE_CHECKS + EXTRA_CHECKS) + "---|",
    ]
    for score in scores:
        marks = " | ".join(_mark(score.checks.get(name)) for name in CORE_CHECKS + EXTRA_CHECKS)
        notes = "; ".join(score.notes).replace("|", "\\|")
        lines.append(f"| {score.case_id} | #{score.issue} | {'PASS' if score.passed else 'FAIL'} | {marks} | {notes} |")

    lines += ["", "## Accuracy per check", "", "| Check | Passed | Meaning |", "|---|---|---|"]
    for name, result in summary["check_accuracy"].items():
        kind = "core" if name in CORE_CHECKS else "extra"
        lines.append(f"| {name} ({kind}) | {result['passed']}/{result['total']} | {CHECK_DESCRIPTIONS[name]} |")

    lines += [
        "",
        "## Cost and behaviour",
        "",
        f"- Runs that succeeded: {summary['runs_succeeded']} of {summary['cases']}",
        f"- Runs that needed a second attempt (transient provider error): {summary['runs_with_extra_attempt']}",
        f"- Average per successful run: {summary['avg_requests']} model requests, {summary['avg_tool_calls']} tool calls, "
        f"{summary['avg_input_tokens']} input tokens, {summary['avg_output_tokens']} output tokens, "
        f"{summary['avg_seconds']} s, {summary['avg_evidence_items']} evidence items",
        f"- Tool calls that returned an ERROR: {summary['tool_errors']}",
        f"- Rejected steps by cause: {summary['retries_by_cause'] or 'none'}",
        "  (unknown_tool = the model called a tool that does not exist, model_retry = our validator rejected the answer, "
        "validation_error = the answer had the wrong format, e.g. plain text)",
        f"- Tool usage: {summary['tool_usage']}",
        f"- Priority rules fired: {summary.get('rules_fired') or 'none'}",
        f"- Answers rejected by a priority rule: {summary.get('priority_rule_retries', 0)}",
        "",
        "## Test cases",
        "",
    ]
    lines += [f"- **{case.id}** (issue #{case.issue}): {case.description}" for case in cases]
    return "\n".join(lines) + "\n"


def use_cases_markdown(title: str, cases: list[TestCase], records: dict[str, RunRecord | None],
                       scores: dict[str, CaseScore]) -> str:
    lines = [
        f"# {title}",
        "",
        "Each use case shows the input prompt given to the agent and the final output it produced.",
        "Tool calls, retries and token usage for every run are in the linked JSON log.",
        "",
    ]
    for case in cases:
        record, score = records.get(case.id), scores[case.id]
        lines += [
            f"## {case.id}: issue #{case.issue}",
            "",
            f"_{case.description}_",
            "",
            f"**Input prompt** (agent: `{case.kind}`):",
            "",
            "```text",
            record.question if record else "(not run)",
            "```",
            "",
        ]
        if record is None:
            lines += ["**Output:** not run", ""]
            continue
        steps = " → ".join(
            step.tool + ("" if step.outcome == "success" else f" ({step.outcome})") for step in record.steps
        )
        lines += [
            f"**Agent steps:** {steps}",
            "",
            "**Final output:**",
            "",
            "```json",
            json.dumps(record.output, indent=2, ensure_ascii=False) if record.success else f"FAILED: {record.error}",
            "```",
            "",
            f"**Evaluation:** {'PASS' if score.passed else 'FAIL'}"
            + (f" ({'; '.join(score.notes)})" if score.notes else ""),
            "",
            f"_{record.requests} model requests, {record.tool_calls} tool calls, {record.input_tokens} input tokens, "
            f"{record.duration_seconds}s, attempts: {record.attempts}, log: `{record.log_file}`_",
            "",
        ]
    return "\n".join(lines)
