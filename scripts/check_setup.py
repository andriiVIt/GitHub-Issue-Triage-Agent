import os

from dotenv import load_dotenv
from pydantic_ai import Agent


load_dotenv()


for name in ["GITHUB_TOKEN", "GROQ_API_KEY"]:
    print(f"{name}: {'OK' if os.getenv(name) else 'MISSING'}")


agent = Agent("groq:openai/gpt-oss-120b")
result = agent.run_sync("Say hello in one short sentence.")
print("LLM answer:", result.output)