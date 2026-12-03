import sys

from pydantic_ai.exceptions import AgentRunError
from pydantic_ai.messages import ToolCallPart, ToolReturnPart

from triage_agent.agent import USAGE_LIMITS, agent


def run(question: str) -> None:
    print("=" * 70)
    print("QUESTION:", question)

    try:
        result = agent.run_sync(question, usage_limits=USAGE_LIMITS)
    except AgentRunError as e:
        # Rate limit that did not clear, too many requests, or the model could not
        # produce a valid answer within the retries: report it and continue
        print(f"\nFAILED: {type(e).__name__}: {e}")
        return

    print("\nAgent steps:")
    for message in result.all_messages():
        for part in message.parts:
            if isinstance(part, ToolCallPart):
                print(f"  -> {part.tool_name}({part.args})")
            elif isinstance(part, ToolReturnPart):
                content = str(part.content)
                if part.outcome == "retried":
                    # The call was rejected: unknown tool, bad arguments or our validator
                    print(f"  !! RETRY ({part.retry.cause}): {content[:300]}")
                elif content.startswith("ERROR"):
                    print(f"  !! TOOL ERROR: {content[:300]}")

    print("\nRESULT:")
    print(result.output.model_dump_json(indent=2))
    print("\nUsage:", result.usage)


# Run one issue:   python -m scripts.try_agent 3
# Run the default: python -m scripts.try_agent
issues = sys.argv[1:] or ["1", "3"]
for number in issues:
    run(f"Triage issue #{number}.")