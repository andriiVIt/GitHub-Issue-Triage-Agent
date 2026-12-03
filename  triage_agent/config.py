import os

from dotenv import load_dotenv

load_dotenv()

GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
GITHUB_REPO = os.getenv("GITHUB_REPO")
MODEL_NAME = os.getenv("MODEL_NAME", "groq:openai/gpt-oss-120b")

if not GITHUB_TOKEN:
    raise RuntimeError("GITHUB_TOKEN is missing. Copy .env.example to .env and fill it in.")
if not GITHUB_REPO or "/" not in GITHUB_REPO:
    raise RuntimeError("GITHUB_REPO must look like 'owner/repo'.")