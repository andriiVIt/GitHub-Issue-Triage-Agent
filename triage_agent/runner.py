"""Runs the agent and records everything it did: every tool call, retry, error and the final answer.

Every run is saved as one JSON file in logs/, so it can be inspected later and used for evaluation.
"""
import json
import time
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel
from pydantic_ai import Agent, capture_run_messages
from pydantic_ai.exceptions import (
    AgentRunError,
    ModelConnectionError,
    ModelEmptyResponseError,
    ModelOverloadedError,
    ModelRateLimitError,
    ModelRequestRejectedError,
    ModelServerError,
    ModelTimeoutError,
)
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    RetryFeedbackPart,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)

from triage_agent.agent import USAGE_LIMITS, duplicate_agent, triage_agent
from triage_agent.config import MODEL_NAME, PROJECT_ROOT

LOG_DIR = PROJECT_ROOT / "logs"
PREVIEW_CHARS = 300

# Provider errors where simply running again often works, e.g. Groq's 400 "output_parse_failed"
# (the model broke the tool call format) or a temporary server problem.
# NOT retried: UsageLimitExceeded (our loop guard) and UnexpectedModelBehavior (validator retries used up).
TRANSIENT_ERRORS = (
    ModelRequestRejectedError,
    ModelServerError,
    ModelOverloadedError,
    ModelTimeoutError,
    ModelConnectionError,
    ModelEmptyResponseError,
    ModelRateLimitError,
)
MAX_ATTEMPTS = 2
SECONDS_BETWEEN_ATTEMPTS = 15

# Pause between issues in a batch, so the Groq tokens-per-minute limit is hit less often
PAUSE_BETWEEN_ISSUES = 10


# ---------- Models ----------

class ToolStep(BaseModel):
    """One tool call made by the LLM, and what happened to it."""
    tool: str
    args: dict
    outcome: str                # "success", "error" (tool returned ERROR), "retried" (call was rejected)
                                # or "no_result" (the run stopped before the call got a result).
                                # tool "(text answer)" = the model answered with text instead of a tool call
    retry_cause: str | None     # e.g. "unknown_tool" or "model_retry" (our validator)
    result_preview: str         # first characters of what the tool returned


class RunRecord(BaseModel):
    """Everything about one agent run."""
    run_id: str
    agent: str                  # which agent ran: "triage" or "duplicate"
    started_at: str
    duration_seconds: float
    model: str
    question: str
    success: bool
    attempts: int               # how many times the whole run was started (see TRANSIENT_ERRORS)
    failed_attempts: list[str]  # errors of earlier attempts that were retried
    output: dict | None
    error: str | None
    steps: list[ToolStep]
    requests: int | None
    tool_calls: int | None
    input_tokens: int | None
    output_tokens: int | None
    log_file: str | None = None


# ---------- Helpers ----------

def _extract_steps(messages: list[ModelMessage], run_succeeded: bool) -> list[ToolStep]:
    """List every step of the run in order: tool calls with their results, and text-only answers.

    A tool call and its result are separate messages; they are matched by the tool_call_id they share.
    """
    steps: list[ToolStep] = []
    by_call_id: dict[str, ToolStep] = {}
    last_text_step: ToolStep | None = None

    for message in messages:
        if isinstance(message, ModelResponse):
            tool_calls = [part for part in message.parts if isinstance(part, ToolCallPart)]
            for call in tool_calls:
                step = ToolStep(tool=call.tool_name, args=call.args_as_dict(), outcome="no_result",
                                retry_cause=None, result_preview="No result (run stopped).")
                steps.append(step)
                by_call_id[call.tool_call_id] = step

            # The model answered with plain text instead of calling a tool
            text = " ".join(part.content for part in message.parts if isinstance(part, TextPart)).strip()
            if text and not tool_calls:
                last_text_step = ToolStep(tool="(text answer)", args={"text": text[:PREVIEW_CHARS]},
                                          outcome="success", retry_cause=None, result_preview="")
                steps.append(last_text_step)

        elif isinstance(message, ModelRequest):
            for part in message.parts:
                if isinstance(part, ToolReturnPart) and part.tool_call_id in by_call_id:
                    step = by_call_id[part.tool_call_id]
                    content = str(part.content)
                    step.result_preview = content[:PREVIEW_CHARS]
                    step.retry_cause = part.retry.cause if part.retry else None
                    if part.outcome == "retried":
                        step.outcome = "retried"
                    elif content.startswith("ERROR"):
                        step.outcome = "error"
                    else:
                        step.outcome = "success"
                elif isinstance(part, RetryFeedbackPart) and last_text_step is not None:
                    # Feedback on a text answer, e.g. "please answer with the final_result tool"
                    last_text_step.outcome = "retried"
                    last_text_step.retry_cause = part.retry.cause if part.retry else None
                    last_text_step.result_preview = str(part.content)[:PREVIEW_CHARS]
                    last_text_step = None

    # The accepted final answer often gets no result message, because the run simply ends
    if run_succeeded and steps and steps[-1].outcome == "no_result":
        steps[-1].outcome = "success"
        steps[-1].result_preview = "Final answer accepted."
    return steps


def _save(record: RunRecord, log_dir: Path) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    path = log_dir / f"{record.run_id}.json"
    # Show the path relative to the project when possible (shorter, same on every machine)
    record.log_file = path.relative_to(PROJECT_ROOT).as_posix() if path.is_relative_to(PROJECT_ROOT) else str(path)
    path.write_text(record.model_dump_json(indent=2), encoding="utf-8")


# ---------- Public functions ----------

def run_agent(agent: Agent, question: str, name: str = "run", log_dir: Path = LOG_DIR) -> RunRecord:
    """Run an agent on one question, never crash, and save a log file.

    Args:
        agent: triage_agent or duplicate_agent.
        question: The prompt for the agent, e.g. "Triage issue #3."
        name: Short label used in the log file name, e.g. "issue-3".
        log_dir: Folder where the JSON log is written.
    """
    started = datetime.now(timezone.utc)
    run_id = f"{started.astimezone():%Y-%m-%d_%H%M%S}_{agent.name}_{name}"
    start_time = time.perf_counter()
    failed_attempts: list[str] = []

    for attempt in range(1, MAX_ATTEMPTS + 1):
        output, error, result = None, None, None
        # capture_run_messages keeps the messages even when the run fails halfway
        with capture_run_messages() as messages:
            try:
                result = agent.run_sync(question, usage_limits=USAGE_LIMITS)
                output = result.output.model_dump()
            except AgentRunError as e:
                error = f"{type(e).__name__}: {e}"
                if isinstance(e, TRANSIENT_ERRORS) and attempt < MAX_ATTEMPTS:
                    failed_attempts.append(error[:PREVIEW_CHARS])
                    time.sleep(SECONDS_BETWEEN_ATTEMPTS)
                    continue
        break

    # Usage: from the result when the run succeeded, otherwise counted from the messages we captured
    responses = [message for message in messages if isinstance(message, ModelResponse)]
    if result is not None:
        requests, tool_calls = result.usage.requests, result.usage.tool_calls
        input_tokens, output_tokens = result.usage.input_tokens, result.usage.output_tokens
    else:
        requests = len(responses)
        tool_calls = sum(isinstance(part, ToolCallPart) for message in responses for part in message.parts)
        input_tokens = sum(message.usage.input_tokens for message in responses)
        output_tokens = sum(message.usage.output_tokens for message in responses)

    record = RunRecord(
        run_id=run_id,
        agent=agent.name,
        started_at=started.isoformat(),
        duration_seconds=round(time.perf_counter() - start_time, 1),
        model=MODEL_NAME,
        question=question,
        success=error is None,
        attempts=attempt,
        failed_attempts=failed_attempts,
        output=output,
        error=error,
        steps=_extract_steps(messages, run_succeeded=error is None),
        requests=requests,
        tool_calls=tool_calls,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
    )
    _save(record, log_dir)
    return record


def run_triage(question: str, name: str = "run", log_dir: Path = LOG_DIR) -> RunRecord:
    return run_agent(triage_agent, question, name, log_dir)


def check_duplicate(issue_number: int, log_dir: Path = LOG_DIR) -> RunRecord:
    question = f"Is issue #{issue_number} a duplicate of an earlier issue? Compare symptoms, affected files and error messages before deciding."
    return run_agent(duplicate_agent, question, f"issue-{issue_number}", log_dir)


def triage_newest(limit: int = 5, log_dir: Path = LOG_DIR,
                  pause_seconds: float = PAUSE_BETWEEN_ISSUES) -> tuple[list[RunRecord], Path]:
    """Triage the newest open issues, one agent run per issue, and write a Markdown report.

    The loop is plain Python, not the LLM: every issue gets its own run, its own validation
    and its own log, and one failing issue cannot break the others.

    Returns the run records and the path of the Markdown report.
    """
    from triage_agent.report import batch_markdown  # imported here to avoid a circular import
    from triage_agent.tools import github

    issues = github.list_issues(state="open", limit=limit)
    records = []
    for index, issue in enumerate(issues):
        if index > 0:
            time.sleep(pause_seconds)  # spread the token use over time (Groq tokens-per-minute limit)
        records.append(run_triage(f"Triage issue #{issue.number}.", name=f"issue-{issue.number}", log_dir=log_dir))

    started = datetime.now().astimezone()
    report_path = log_dir / f"{started:%Y-%m-%d_%H%M%S}_newest-{limit}.md"
    log_dir.mkdir(parents=True, exist_ok=True)
    report_path.write_text(batch_markdown(f"Triage of the {len(issues)} newest open issues", records), encoding="utf-8")
    return records, report_path
