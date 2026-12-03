from pydantic_ai import Agent, ModelRetry, UsageLimits

from triage_agent.config import MODEL_NAME
from triage_agent.models import TriageResult
from triage_agent.tools import code_search, github, stacktrace
from triage_agent.validators import validate_triage

INSTRUCTIONS = """
You are a GitHub issue triage assistant for maintainers.

Workflow:
1. Read the issue with get_issue and call get_repo_labels.
2. If the issue contains a Python stack trace ("Traceback (most recent call last)"), call get_stack_trace.
   Frames marked in_project=false are library or standard library code: the bug is almost never there.
   Start at deepest_project_frame, read that function with read_file, and decide if it is the culprit
   or if the bad value comes from a caller. If code_matches_repo is false, the trace is from another
   version of the code, so line numbers may be wrong.
3. If the issue is about the code (bug, crash, slowness, question about a feature):
   - Use search_code with concrete keywords from the issue: routes (e.g. /dashboard),
     function names, error messages, feature words (e.g. export, password). One keyword per search.
   - Use read_file on the most relevant files to confirm what the code does.
   - Look further than the first match: the place where a symptom shows up is not always the cause.
4. Fill in the result. Back every important claim with an evidence item. Set culprit to the function
   that is most likely responsible and explain why in root_cause.

Rules:
- Only use facts from tool results. Never invent issue numbers, files, line numbers, labels or content.
- Evidence snippets must be copied exactly: from the issue text, or from one code line
  without the "N: " line number prefix that read_file adds.
- likely_files may only contain paths returned by search_code, list_code_files or read_file.
- Only suggest labels that exist in the repository.
- If the issue does not contain enough information, do not guess a cause: ask the reporter,
  leave likely_files and culprit empty, set root_cause to "unknown" and confidence to "low".
- If a tool returns a message starting with "ERROR", take it into account. Do not repeat the same failing call.
- When searching issues, use 1-3 short keywords, not full sentences.
"""

agent = Agent(
    MODEL_NAME,
    instructions=INSTRUCTIONS,
    output_type=TriageResult,
    retries={"output": 3},
    # Groq free tier allows 8000 tokens per minute. On a 429 error the Groq SDK
    # waits as long as Groq asks (the retry-after header) and tries again.
    model_settings={"max_retries": 8},
)

# Safety net: stop a run that loops and keeps calling the model
USAGE_LIMITS = UsageLimits(request_limit=20)


@agent.output_validator
def validate_output(output: TriageResult) -> TriageResult:
    """Deterministic check of the final answer. Any problem is sent back to the LLM to fix."""
    problems = validate_triage(output)
    if problems:
        raise ModelRetry("Your answer has problems. Fix them:\n- " + "\n- ".join(problems))
    return output


# ---------- GitHub tools ----------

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


# ---------- Code tools ----------

@agent.tool_plain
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


@agent.tool_plain
def list_code_files() -> list[str]:
    """List all source files of the project, to get an overview of its structure."""
    return code_search.list_code_files()


@agent.tool_plain
def search_code(query: str) -> list[code_search.CodeMatch] | str:
    """Search all source files for a keyword (case-insensitive). Returns file, line number and the line.

    Args:
        query: One keyword or short phrase, for example "session_version", "/dashboard" or "def export".
    """
    try:
        return code_search.search_code(query)
    except code_search.CodeSearchError as e:
        return f"ERROR: {e}"


@agent.tool_plain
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
