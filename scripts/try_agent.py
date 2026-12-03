import sys

from scripts.show import print_record
from triage_agent.runner import run_triage

# Run one issue:   python -m scripts.try_agent 3
# Run the default: python -m scripts.try_agent
for number in sys.argv[1:] or ["1", "3"]:
    print("=" * 70)
    question = f"Triage issue #{number}."
    print("QUESTION:", question)
    print_record(run_triage(question, name=f"issue-{number}"))
