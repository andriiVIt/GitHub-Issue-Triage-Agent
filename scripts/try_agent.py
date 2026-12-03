import json
import sys

from triage_agent.runner import run_triage

ICONS = {"success": "->", "error": "!! TOOL ERROR", "retried": "!! RETRY", "no_result": "?? NO RESULT"}


def show(number: str) -> None:
    print("=" * 70)
    question = f"Triage issue #{number}."
    print("QUESTION:", question)

    record = run_triage(question, name=f"issue-{number}")

    print("\nAgent steps:")
    for step in record.steps:
        cause = f" ({step.retry_cause})" if step.retry_cause else ""
        print(f"  {ICONS[step.outcome]}{cause} {step.tool}({json.dumps(step.args)[:150]})")
        if step.outcome != "success":
            print(f"       {step.result_preview[:200]}")

    if record.success:
        print("\nRESULT:")
        print(json.dumps(record.output, indent=2))
    else:
        print("\nFAILED:", record.error)

    print(
        f"\nrequests={record.requests} tool_calls={record.tool_calls} "
        f"input_tokens={record.input_tokens} output_tokens={record.output_tokens} "
        f"time={record.duration_seconds}s"
    )
    print("Log saved to:", record.log_file)


# Run one issue:   python -m scripts.try_agent 3
# Run the default: python -m scripts.try_agent
for number in sys.argv[1:] or ["1", "3"]:
    show(number)
