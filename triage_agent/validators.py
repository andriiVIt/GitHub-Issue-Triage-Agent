"""Deterministic checks of the agent's answer. No LLM is involved here.

Each function returns a list of problems (empty list = everything is fine).
The agent turns these problems into a ModelRetry, so the LLM gets a chance to fix its answer.
"""
import re
from collections.abc import Callable

from triage_agent.models import IMPACT_FACTS, DuplicateResult, TriageResult
from triage_agent.priority_rules import Rule, priority_problems
from triage_agent.tools import code_search, github

ISSUE_SOURCE = re.compile(r"^issue\s*#(\d+)$", re.IGNORECASE)
LINE_PREFIX = re.compile(r"^\s*\d+:\s?")
SNIPPET_WINDOW = 3  # a code snippet may be up to 3 lines away from the given line number
MENTION = re.compile(r"(?<![\w.])@[A-Za-z0-9-]+")  # @username would notify that GitHub user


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


def reply_problems(result: TriageResult) -> list[str]:
    """The suggested reply must not @-mention anyone: posting it would send them a notification."""
    mentions = MENTION.findall(result.maintainer_reply)
    if not mentions:
        return []
    return [f"maintainer_reply must not @-mention users ({', '.join(mentions)}). Write it without mentions."]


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


def impact_citation_problems(result: TriageResult) -> list[str]:
    """Every true impact fact (and users_affected 'all') must cite existing evidence items."""
    impact = result.impact
    problems = []
    for fact in impact.cited:
        if fact not in IMPACT_FACTS:
            problems.append(f"impact.cited has unknown fact '{fact}'. Use only: {IMPACT_FACTS}")

    needs_citation = [fact for fact in IMPACT_FACTS if getattr(impact, fact) is True]
    if impact.users_affected == "all":
        needs_citation.append("users_affected")
    for fact in needs_citation:
        if not impact.cited.get(fact):
            value = '"all"' if fact == "users_affected" else "true"
            problems.append(
                f"impact.{fact} is {value} but cites no evidence. "
                f'Add it to impact.cited, e.g. {{"{fact}": [1]}}.'
            )

    for fact, numbers in impact.cited.items():
        bad = [number for number in numbers if not 1 <= number <= len(result.evidence)]
        if bad:
            problems.append(
                f"impact.cited['{fact}'] refers to evidence {bad}, but there are only "
                f"{len(result.evidence)} evidence items (numbered from 1)."
            )
    return problems


def evidence_problems(
    result: TriageResult | DuplicateResult,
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


def validate_triage(result: TriageResult, rules: list[Rule]) -> list[str]:
    """Run all checks. Labels are loaded from GitHub, files and snippets from disk and GitHub.

    Priority problems come first, so they are visible in the shortened previews in the logs.
    """
    return (
        priority_problems(result, rules)
        + impact_citation_problems(result)
        + label_problems(result, github.get_repo_labels())
        + reply_problems(result)
        + file_problems(result)
        + culprit_problems(result)
        + evidence_problems(result)
    )


def duplicate_problems(
    result: DuplicateResult,
    issue_loader: Callable[[int], github.Issue] | None = None,
) -> list[str]:
    """Consistency checks for a duplicate decision."""
    issue_loader = issue_loader or github.get_issue
    problems = []

    if result.is_duplicate and result.duplicate_of is None:
        problems.append("is_duplicate is true, but duplicate_of is empty.")
    if not result.is_duplicate and result.duplicate_of is not None:
        problems.append("is_duplicate is false, but duplicate_of is set. Use related_issues for similar issues.")

    if result.duplicate_of is not None:
        if result.duplicate_of == result.issue_number:
            problems.append("An issue cannot be a duplicate of itself.")
        elif result.duplicate_of > result.issue_number:
            problems.append(
                f"duplicate_of must be an EARLIER issue. #{result.duplicate_of} is newer than "
                f"#{result.issue_number}, so #{result.duplicate_of} would be the duplicate, not this one."
            )
        if result.duplicate_of not in result.candidates_checked:
            problems.append(f"duplicate_of #{result.duplicate_of} must be in candidates_checked (read it first).")

    for number in {result.issue_number, *result.related_issues, *result.candidates_checked}:
        try:
            issue_loader(number)
        except github.GitHubError as e:
            problems.append(str(e))

    if result.is_duplicate and result.duplicate_of is not None:
        quoted = {
            int(match.group(1))
            for item in result.evidence
            if (match := ISSUE_SOURCE.match(item.source.strip()))
        }
        missing = {result.issue_number, result.duplicate_of} - quoted
        if missing:
            problems.append(
                "A duplicate needs evidence quoted from both issues. Missing quotes from: "
                + ", ".join(f"issue #{number}" for number in sorted(missing))
            )
    return problems


def validate_duplicate(result: DuplicateResult) -> list[str]:
    return duplicate_problems(result) + evidence_problems(result)
