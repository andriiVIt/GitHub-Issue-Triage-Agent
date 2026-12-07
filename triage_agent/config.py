import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# Folder that contains triage_agent/, demo_app/, scripts/ ...
PROJECT_ROOT = Path(__file__).resolve().parent.parent

GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
GITHUB_REPO = os.getenv("GITHUB_REPO")
MODEL_NAME = os.getenv("MODEL_NAME", "groq:openai/gpt-oss-120b")

# The only folder the agent is allowed to read code from
CODE_ROOT = os.getenv("CODE_ROOT", "demo_app")

# Project priority rules (optional; without the file only the built-in rules apply)
PRIORITY_RULES_FILE = PROJECT_ROOT / os.getenv("PRIORITY_RULES", "priority_rules.toml")
# When the user names the file explicitly, a missing file is an error (probably a typo), not "no rules"
PRIORITY_RULES_REQUIRED = bool(os.getenv("PRIORITY_RULES"))

if not GITHUB_TOKEN:
    raise RuntimeError("GITHUB_TOKEN is missing. Copy .env.example to .env and fill it in.")
if not GITHUB_REPO or "/" not in GITHUB_REPO:
    raise RuntimeError("GITHUB_REPO must look like 'owner/repo'.")
if not (PROJECT_ROOT / CODE_ROOT).is_dir():
    raise RuntimeError(f"CODE_ROOT folder '{CODE_ROOT}' does not exist in {PROJECT_ROOT}.")
