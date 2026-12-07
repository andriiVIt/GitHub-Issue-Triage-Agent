"""Turns run records into a Markdown report for maintainers (deterministic, no LLM)."""
from triage_agent.runner import RunRecord


def _cell(text: str) -> str:
    """Make text safe for a Markdown table cell."""
    return " ".join(str(text).split()).replace("|", "\\|")


def _rules_text(out: dict) -> str:
    """The priority rules that applied (older logs have none recorded)."""
    rules = out.get("applied_rules") or []
    return "rules: " + "; ".join(rules) if rules else "no rules applied"


def batch_markdown(title: str, records: list[RunRecord]) -> str:
    succeeded = [record for record in records if record.success]
    lines = [
        f"# {title}",
        "",
        f"{len(succeeded)} of {len(records)} issues triaged successfully.",
        "",
        "| Issue | Priority | Labels | Component | Culprit | Confidence |",
        "|---|---|---|---|---|---|",
    ]
    for record in records:
        if not record.success:
            lines.append(f"| {_cell(record.question)} | - | - | - | FAILED: {_cell(record.error or '')[:80]} | - |")
            continue
        out = record.output
        culprit = out.get("culprit")
        culprit_text = f"`{culprit['file']}:{culprit['line']}` {culprit['function']}" if culprit else "-"
        lines.append(
            f"| #{out['issue_number']} | {out['priority']} | {_cell(', '.join(out['labels']))} | "
            f"{_cell(out['component']) or '-'} | {_cell(culprit_text)} | {out['confidence']} |"
        )

    lines += ["", "## Details", ""]
    for record in records:
        if not record.success:
            lines += [f"### {record.question}", "", f"**Failed:** {record.error}", ""]
            continue
        out = record.output
        lines += [
            f"### #{out['issue_number']}: {out['summary']}",
            "",
            f"**Root cause:** {out['root_cause']}",
            "",
            f"**Priority:** {out['priority']} ({_rules_text(out)})",
            "",
        ]
        if out["questions_for_reporter"]:
            lines.append("**Questions for the reporter:**")
            lines += [f"- {question}" for question in out["questions_for_reporter"]]
            lines.append("")
        lines += [
            "**Suggested reply:**",
            "",
            f"> {out['maintainer_reply']}",
            "",
            f"_Run: {record.requests} model requests, {record.tool_calls} tool calls, "
            f"{record.duration_seconds}s, log `{record.log_file}`_",
            "",
        ]
    return "\n".join(lines)
