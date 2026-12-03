"""Deterministic checks of the agent's answer. No LLM is involved here.

Each function returns a list of problems (empty list = everything is fine).
The agent turns these problems into a ModelRetry, so the LLM gets a chance to fix its answer.
"""
import re
from collections.abc import Callable

from triage_agent.models import TriageResult
from triage_agent.tools import code_search, github

ISSUE_SOURCE = re.compile(r"^issue\s*#(\d+)$", re.IGNORECASE)
LINE_PREFIX = re.compile(r"^\s*\d+:\s?")
SNIPPET_WINDOW = 3  # a code snippet may be up to 3 lines away from the given line number


def _normalize(text: str) -> str:
    """Ignore differences in whitespace and upper/lower case when comparing quotes."""
    return " ".join(text.split()).lower()


def _strip_line_numbers(snippet: str) -> str:
    """Remove '21: ' prefixes in case the model copied them from read_file."""
    return "\n".join(LINE_PREFIX.sub("", line) for line in snippet.splitlines())


def label_problems(result: TriageResult, existing_labels: list[str]) -> list[str]:
    invalid = [label for label in result.labels if label not in existing_labels]
    if not invalid:
        return []
    return [f"Labels {invalid} do not exist in the repository. Use only: {sorted(existing_labels)}"]


def file_problems(result: TriageResult) -> list[str]:
    problems = []
    for path in result.likely_files:
        try:
            code_search.read_lines(path)
        except code_search.CodeSearchError as e:
            problems.append(f"likely_files: {e}")
    return problems


def culprit_problems(result: TriageResult) -> list[str]:
    """The culprit file must exist, the line must exist, and the function must be defined in that file."""
    culprit = result.culprit
    if culprit is None:
        return []
    try:
        lines = code_search.read_lines(culprit.file)
    except code_search.CodeSearchError as e:
        return [f"culprit: {e}"]

    path = code_search.normalize_path(culprit.file)
    problems = []
    if not 1 <= culprit.line <= len(lines):
        problems.append(f"culprit: '{path}' has {len(lines)} lines, line {culprit.line} does not exist.")

    definition = re.compile(rf"^\s*(async\s+)?def\s+{re.escape(culprit.function)}\s*\(")
    if not any(definition.match(line) for line in lines):
        problems.append(f"culprit: function '{culprit.function}' is not defined in '{path}'.")
    return problems


def evidence_problems(
    result: TriageResult,
    issue_loader: Callable[[int], github.Issue] | None = None,
) -> list[str]:
    # Tests can pass a fake loader; normally we read the issue from GitHub
    issue_loader = issue_loader or github.get_issue
    problems = []
    issue_texts: dict[int, str] = {}

    for item in result.evidence:
        snippet = _normalize(_strip_line_numbers(item.snippet))
        if not snippet:
            problems.append(f"Evidence from '{item.source}' has an empty snippet.")
            continue

        issue_match = ISSUE_SOURCE.match(item.source.strip())

        # --- Evidence from an issue ---
        if issue_match:
            number = int(issue_match.group(1))
            if number not in issue_texts:
                try:
                    issue = issue_loader(number)
                except github.GitHubError as e:
                    problems.append(f"Evidence source 'issue #{number}': {e}")
                    continue
                parts = [issue.title, issue.body] + [comment.body for comment in issue.comments]
                issue_texts[number] = _normalize("\n".join(parts))
            if snippet not in issue_texts[number]:
                problems.append(f"Snippet '{item.snippet}' is not found in issue #{number}. Quote the issue exactly.")
            continue

        # --- Evidence from a file ---
        try:
            lines = code_search.read_lines(item.source)
        except code_search.CodeSearchError as e:
            problems.append(f"Evidence source: {e}")
            continue

        path = code_search.normalize_path(item.source)
        if item.line is None:
            problems.append(f"Evidence from '{path}' needs a line number.")
            continue
        if not 1 <= item.line <= len(lines):
            problems.append(f"'{path}' has {len(lines)} lines, line {item.line} does not exist.")
            continue

        start = max(0, item.line - 1 - SNIPPET_WINDOW)
        end = min(len(lines), item.line + SNIPPET_WINDOW)
        window = _normalize("\n".join(lines[start:end]))
        if snippet not in window:
            problems.append(
                f"Snippet '{item.snippet}' is not found near line {item.line} of '{path}'. "
                "Use read_file and copy the code exactly."
            )

    return problems


def validate_triage(result: TriageResult) -> list[str]:
    """Run all checks. Labels are loaded from GitHub, files and snippets from disk and GitHub."""
    return (
        label_problems(result, github.get_repo_labels())
        + file_problems(result)
        + culprit_problems(result)
        + evidence_problems(result)
    )
