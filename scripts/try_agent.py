from pydantic_ai.messages import RetryPromptPart, ToolCallPart

from triage_agent.agent import agent


def run(question: str) -> None:
    print("=" * 60)
    print("QUESTION:", question)

    result = agent.run_sync(question)

    print("\nAgent steps:")
    for message in result.all_messages():
        for part in message.parts:
            if isinstance(part, ToolCallPart):
                print(f"  -> {part.tool_name}({part.args})")
            elif isinstance(part, RetryPromptPart):
                print(f"  !! RETRY: {part.content}")

    print("\nRESULT:")
    print(result.output.model_dump_json(indent=2))
    print("\nUsage:", result.usage)


run("Triage issue #1.")
run("Triage issue #50.")