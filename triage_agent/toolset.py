"""All tools the LLM can call. Shared by every agent in agent.py.

Each tool wraps a plain function from tools/ and turns expected problems into "ERROR: ..." text,
so the model can react to them instead of the whole run crashing.
"""
from pydantic_ai.toolsets import FunctionToolset

from triage_agent.tools import code_search, github, similarity, stacktrace

triage_tools = FunctionToolset()


# ---------- GitHub tools ----------

@triage_tools.tool_plain
def get_issue(number: int) -> github.Issue | str:
    """Fetch one GitHub issue by its number, including title, body, labels and comments.

    Args:
        number: The issue number, for example 184.
    """
    try:
        return github.get_issue(number)
    except github.GitHubError as e:
        return f"ERROR: {e}"


@triage_tools.tool_plain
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


@triage_tools.tool_plain
def search_issues(query: str, state: str = "all") -> list[github.IssueSummary]:
    """Search issues by keywords in their title and body.

    Args:
        query: 1-3 short keywords, for example "password reset".
        state: "open", "closed" or "all".
    """
    return github.search_issues(query=query, state=state)


@triage_tools.tool_plain
def get_repo_labels() -> list[str]:
    """Return all label names that exist in the repository. Only these labels may be suggested."""
    return github.get_repo_labels()


@triage_tools.tool_plain
def find_similar_issues(issue_number: int, limit: int = 5) -> list[similarity.SimilarIssue] | str:
    """Rank all other issues (open and closed) by how similar their text is to this issue.

    The score is word overlap (TF-IDF cosine, 0.0-1.0). A high score is only a hint:
    issues with different wording can still be duplicates, and similar wording can be different bugs.

    Args:
        issue_number: The issue to compare, for example 184.
        limit: How many candidates to return (1-10).
    """
    try:
        issues = github.list_issue_texts()
    except github.GitHubError as e:
        return f"ERROR: {e}"
    if issue_number not in issues:
        return f"ERROR: Issue #{issue_number} not found among the newest issues."

    return similarity.rank_similar(
        issue_number,
        texts={number: f"{title}\n{body}" for number, (title, body, _) in issues.items()},
        titles={number: title for number, (title, _, _) in issues.items()},
        states={number: state for number, (_, _, state) in issues.items()},
        limit=min(limit, 10),
    )


# ---------- Code tools ----------

@triage_tools.tool_plain
def get_stack_trace(issue_number: int) -> stacktrace.StackTrace | str:
    """Parse the Python stack trace in an issue (body and comments) into frames.

    Marks which frames are our project's code and which are library code,
    and returns the deepest frame in our own code.

    Args:
        issue_number: The issue that contains the stack trace, for example 3.
    """
    try:
        issue = github.get_issue(issue_number)
    except github.GitHubError as e:
        return f"ERROR: {e}"
    text = "\n".join([issue.body] + [comment.body for comment in issue.comments])
    try:
        return stacktrace.parse_stack_trace(text)
    except stacktrace.StackTraceError as e:
        return f"ERROR: {e}"


@triage_tools.tool_plain
def list_code_files() -> list[str]:
    """List all source files of the project, to get an overview of its structure."""
    return code_search.list_code_files()


@triage_tools.tool_plain
def search_code(query: str) -> list[code_search.CodeMatch] | str:
    """Search all source files for a keyword (case-insensitive). Returns file, line number and the line.

    Args:
        query: One keyword or short phrase, for example "session_version", "/dashboard" or "def export".
    """
    try:
        return code_search.search_code(query)
    except code_search.CodeSearchError as e:
        return f"ERROR: {e}"


@triage_tools.tool_plain
def read_file(path: str, start_line: int = 1, end_line: int | None = None) -> code_search.FileSnippet | str:
    """Read lines from a source file. Every line is prefixed with its line number.

    Args:
        path: File path as returned by search_code or list_code_files, e.g. "demo_app/auth/session.py".
        start_line: First line to read (1-based).
        end_line: Last line to read. Leave empty to read to the end of the file.
    """
    try:
        return code_search.read_file(path, start_line, end_line)
    except code_search.CodeSearchError as e:
        return f"ERROR: {e}"
