from pydantic_ai import Agent, ModelRetry

from triage_agent.config import MODEL_NAME
from triage_agent.models import TriageResult
from triage_agent.tools import github

INSTRUCTIONS = """
You are a GitHub issue triage assistant for maintainers.

Rules:
- Always use the tools to look things up. Never invent issue numbers, labels or content.
- Only state facts that appear in tool results. Check comment authors before claiming
  that other users are affected.
- Only suggest labels that exist in the repository: call get_repo_labels first.
- When searching issues, use 1-3 short keywords, not full sentences.
- If a tool returns a message starting with "ERROR", explain it in the summary and set confidence to "low".
"""

agent = Agent(
    MODEL_NAME,
    instructions=INSTRUCTIONS,
    output_type=TriageResult,
    retries={"output": 2},
)


@agent.output_validator
def check_labels(output: TriageResult) -> TriageResult:
    """Reject the answer if it contains labels that do not exist in the repository."""
    existing = set(github.get_repo_labels())
    invalid = [label for label in output.labels if label not in existing]
    if invalid:
        raise ModelRetry(
            f"These labels do not exist in the repository: {invalid}. "
            f"Use only labels from this list: {sorted(existing)}"
        )
    return output


@agent.tool_plain
def get_issue(number: int) -> github.Issue | str:
    """Fetch one GitHub issue by its number, including title, body, labels and comments.

    Args:
        number: The issue number, for example 184.
    """
    try:
        return github.get_issue(number)
    except github.GitHubError as e:
        return f"ERROR: {e}"


@agent.tool_plain
def list_issues(state: str = "open", limit: int = 5) -> list[github.IssueSummary] | str:
    """List the newest issues in the repository, newest first.

    Args:
        state: Which issues to list: "open", "closed" or "all".
        limit: How many issues to return (1-20).
    """
    try:
        return github.list_issues(state=state, limit=min(limit, 20))
    except github.GitHubError as e:
        return f"ERROR: {e}"


@agent.tool_plain
def search_issues(query: str, state: str = "all") -> list[github.IssueSummary]:
    """Search issues by keywords in their title and body.

    Args:
        query: 1-3 short keywords, for example "password reset".
        state: "open", "closed" or "all".
    """
    return github.search_issues(query=query, state=state)


@agent.tool_plain
def get_repo_labels() -> list[str]:
    """Return all label names that exist in the repository. Only these labels may be suggested."""
    return github.get_repo_labels()