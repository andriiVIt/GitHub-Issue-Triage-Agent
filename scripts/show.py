"""Pretty-print a RunRecord in the console (shared by the try_* scripts)."""
import json

from triage_agent.runner import RunRecord

ICONS = {"success": "->", "error": "!! TOOL ERROR", "retried": "!! RETRY", "no_result": "?? NO RESULT"}


def print_record(record: RunRecord) -> None:
    print("\nAgent steps:")
    for step in record.steps:
        cause = f" ({step.retry_cause})" if step.retry_cause else ""
        print(f"  {ICONS[step.outcome]}{cause} {step.tool}({json.dumps(step.args)[:150]})")
        if step.outcome != "success":
            print(f"       {step.result_preview[:200]}")

    for failure in record.failed_attempts:
        print(f"\n  !! ATTEMPT FAILED AND WAS RETRIED: {failure[:200]}")

    if record.success:
        print("\nRESULT:")
        print(json.dumps(record.output, indent=2))
    else:
        print("\nFAILED:", record.error)

    print(
        f"\nrequests={record.requests} tool_calls={record.tool_calls} "
        f"input_tokens={record.input_tokens} output_tokens={record.output_tokens} "
        f"attempts={record.attempts} time={record.duration_seconds}s"
    )
    print("Log saved to:", record.log_file)
