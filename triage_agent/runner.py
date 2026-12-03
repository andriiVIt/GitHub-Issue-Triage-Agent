"""Runs the agent and records everything it did: every tool call, retry, error and the final answer.

Every run is saved as one JSON file in logs/, so it can be inspected later and used for evaluation.
"""
import json
import time
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel
from pydantic_ai import capture_run_messages
from pydantic_ai.exceptions import AgentRunError
from pydantic_ai.messages import ModelMessage, ToolCallPart, ToolReturnPart

from triage_agent.agent import USAGE_LIMITS, agent
from triage_agent.config import MODEL_NAME, PROJECT_ROOT

LOG_DIR = PROJECT_ROOT / "logs"
PREVIEW_CHARS = 300


# ---------- Models ----------

class ToolStep(BaseModel):
    """One tool call made by the LLM, and what happened to it."""
    tool: str
    args: dict
    outcome: str                # "success", "error" (tool returned ERROR), "retried" (call was rejected)
                                # or "no_result" (the run stopped before the call got a result)
    retry_cause: str | None     # e.g. "unknown_tool" or "model_retry" (our validator)
    result_preview: str         # first characters of what the tool returned


class RunRecord(BaseModel):
    """Everything about one agent run."""
    run_id: str
    started_at: str
    duration_seconds: float
    model: str
    question: str
    success: bool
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
    """List every tool call in order, together with its result (matched by tool_call_id)."""
    calls: list[ToolCallPart] = []
    returns: dict[str, ToolReturnPart] = {}

    for message in messages:
        for part in message.parts:
            if isinstance(part, ToolCallPart):
                calls.append(part)
            elif isinstance(part, ToolReturnPart):
                returns[part.tool_call_id] = part

    steps: list[ToolStep] = []
    for index, call in enumerate(calls):
        result = returns.get(call.tool_call_id)

        if result is None:
            # The accepted final answer often gets no result message, because the run simply ends
            is_accepted_answer = run_succeeded and index == len(calls) - 1
            outcome = "success" if is_accepted_answer else "no_result"
            preview = "Final answer accepted." if is_accepted_answer else "No result (run stopped)."
            retry_cause = None
        else:
            preview = str(result.content)
            if result.outcome == "retried":
                outcome = "retried"
            elif preview.startswith("ERROR"):
                outcome = "error"
            else:
                outcome = "success"
            retry_cause = result.retry.cause if result.retry else None

        steps.append(
            ToolStep(
                tool=call.tool_name,
                args=call.args_as_dict(),
                outcome=outcome,
                retry_cause=retry_cause,
                result_preview=preview[:PREVIEW_CHARS],
            )
        )
    return steps


def _save(record: RunRecord, log_dir: Path) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    path = log_dir / f"{record.run_id}.json"
    # Show the path relative to the project when possible (shorter, same on every machine)
    record.log_file = path.relative_to(PROJECT_ROOT).as_posix() if path.is_relative_to(PROJECT_ROOT) else str(path)
    path.write_text(record.model_dump_json(indent=2), encoding="utf-8")


# ---------- Public function ----------

def run_triage(question: str, name: str = "run", log_dir: Path = LOG_DIR) -> RunRecord:
    """Run the agent on one question, never crash, and save a log file.

    Args:
        question: The prompt for the agent, e.g. "Triage issue #3."
        name: Short label used in the log file name, e.g. "issue-3".
        log_dir: Folder where the JSON log is written.
    """
    started = datetime.now(timezone.utc)
    run_id = f"{started.astimezone():%Y-%m-%d_%H%M%S}_{name}"
    start_time = time.perf_counter()

    output, error, usage = None, None, None

    # capture_run_messages keeps the messages even when the run fails halfway
    with capture_run_messages() as messages:
        try:
            result = agent.run_sync(question, usage_limits=USAGE_LIMITS)
            output = result.output.model_dump()
            usage = result.usage
        except AgentRunError as e:
            error = f"{type(e).__name__}: {e}"

    record = RunRecord(
        run_id=run_id,
        started_at=started.isoformat(),
        duration_seconds=round(time.perf_counter() - start_time, 1),
        model=MODEL_NAME,
        question=question,
        success=error is None,
        output=output,
        error=error,
        steps=_extract_steps(messages, run_succeeded=error is None),
        requests=usage.requests if usage else None,
        tool_calls=usage.tool_calls if usage else None,
        input_tokens=usage.input_tokens if usage else None,
        output_tokens=usage.output_tokens if usage else None,
    )
    _save(record, log_dir)
    return record
