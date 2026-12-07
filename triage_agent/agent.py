"""The agents: an LLM + instructions + the shared tools + a deterministic output validator.

- triage_agent:    triages one issue (TriageResult)
- duplicate_agent: decides if an issue duplicates an earlier one (DuplicateResult)
"""
from pydantic_ai import Agent, ModelRetry, UsageLimits

from triage_agent.config import MODEL_NAME, PRIORITY_RULES_FILE, PRIORITY_RULES_REQUIRED
from triage_agent.models import DuplicateResult, TriageResult
from triage_agent.priority_rules import describe_applied, load_rules, rules_prompt
from triage_agent.toolset import triage_tools
from triage_agent.validators import validate_duplicate, validate_triage

# Groq free tier allows 8000 tokens per minute. On a 429 error the Groq SDK
# waits as long as Groq asks (the retry-after header) and tries again.
MODEL_SETTINGS = {"max_retries": 8}

# Safety net: stop a run that loops and keeps calling the model
USAGE_LIMITS = UsageLimits(request_limit=20)

# Built-in priority rules + the project's rules file. An invalid file stops the program here.
RULES = load_rules(PRIORITY_RULES_FILE, required=PRIORITY_RULES_REQUIRED)

COMMON_RULES = """
Rules:
- Only use facts from tool results. Never invent issue numbers, files, line numbers, labels or content.
- Evidence snippets must be copied exactly: from the issue text, or from one code line
  without the "N: " line number prefix that read_file adds. Use source "issue #N" for issue text.
- If a tool returns a message starting with "ERROR", take it into account. Do not repeat the same failing call.
- When searching issues, use 1-3 short keywords, not full sentences.
"""


def _retry_on_problems(problems: list[str]) -> None:
    """Send the problems found by the validator back to the LLM so it can fix its answer."""
    if problems:
        raise ModelRetry("Your answer has problems. Fix them:\n- " + "\n- ".join(problems))


# ---------- Triage agent ----------

TRIAGE_INSTRUCTIONS = """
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
   - Questions about a feature ("Can I...?", "Is it possible...?") are about the code too: check with
     search_code what the code supports, answer from that, and put the relevant file in likely_files.
4. Fill in the result. Back every important claim with an evidence item. Set culprit to the function
   that is most likely responsible and explain why in root_cause.
5. Fill in impact with facts from the issue and the code. For every true fact (and users_affected 'all')
   list the supporting evidence numbers in impact.cited. Choose a priority allowed by the priority rules below.

Extra rules for triage:
- likely_files may only contain paths returned by search_code, list_code_files or read_file.
- Only suggest labels that exist in the repository.
- If the issue does not contain enough information, do not guess a cause: ask the reporter,
  leave likely_files and culprit empty, set root_cause to "unknown" and confidence to "low".

Priority rules:
""" + rules_prompt(RULES) + "\n" + COMMON_RULES

triage_agent = Agent(
    MODEL_NAME,
    name="triage",
    instructions=TRIAGE_INSTRUCTIONS,
    output_type=TriageResult,
    toolsets=[triage_tools],
    retries={"output": 3},
    model_settings=MODEL_SETTINGS,
)


@triage_agent.output_validator
def validate_triage_output(output: TriageResult) -> TriageResult:
    _retry_on_problems(validate_triage(output, RULES))
    output.applied_rules = describe_applied(output, RULES)  # written by our code, not by the LLM
    return output


# ---------- Duplicate agent ----------

DUPLICATE_INSTRUCTIONS = """
You are a GitHub issue triage assistant. Your task: decide whether an issue is a duplicate
of an EARLIER issue (a lower issue number).

Workflow:
1. Read the issue with get_issue.
2. Call find_similar_issues to get candidates. The score only measures word overlap: use it to choose
   which issues to inspect, never as the decision itself.
3. Read the top candidates with get_issue (at least the 2-3 best ones) and compare them on:
   - symptoms: what the user sees and does,
   - affected code: which files/functions are involved. If an issue contains a stack trace, you MUST
     call get_stack_trace for it and compare the exception types and the deepest project frames.
     Otherwise use search_code/read_file with keywords from the issues.
   - error messages: are they the same exception and message?
4. Decide:
   - duplicate: same underlying problem (same root cause), even if it is worded differently.
   - related (not duplicate): same page, feature or code path, but a different problem.
   - Same words or the same page alone are NOT enough for a duplicate.

Extra rules for duplicates:
- duplicate_of must be an earlier issue (lower number) than the issue you check.
- If is_duplicate is true, include evidence quoted from BOTH issues.
- Put similar but different issues in related_issues, not in duplicate_of.
- symptoms_comparison, code_comparison and error_comparison may only state what the issues and tools
  actually say. Do not add details (status codes, pages, errors) that are not in the issue text.
""" + COMMON_RULES

duplicate_agent = Agent(
    MODEL_NAME,
    name="duplicate",
    instructions=DUPLICATE_INSTRUCTIONS,
    output_type=DuplicateResult,
    toolsets=[triage_tools],
    retries={"output": 3},
    model_settings=MODEL_SETTINGS,
)


@duplicate_agent.output_validator
def validate_duplicate_output(output: DuplicateResult) -> DuplicateResult:
    _retry_on_problems(validate_duplicate(output))
    return output
