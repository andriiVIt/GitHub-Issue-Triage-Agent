"""Check issues for duplicates.

First shows the deterministic similarity ranking (no LLM), then lets the duplicate agent decide.

    python -m scripts.try_duplicate 2      -> expected: duplicate of #1
    python -m scripts.try_duplicate 5      -> expected: NOT a duplicate (only related to #1/#2)
    python -m scripts.try_duplicate 4      -> expected: NOT a duplicate of #3 (same code path, other bug)
"""
import sys

from scripts.show import print_record
from triage_agent.runner import check_duplicate
from triage_agent.toolset import find_similar_issues

for number in [int(arg) for arg in sys.argv[1:]] or [2]:
    print("=" * 70)
    print(f"Similarity ranking for #{number} (deterministic, no LLM):")
    candidates = find_similar_issues(number, limit=5)
    if isinstance(candidates, str):
        print(" ", candidates)
    else:
        for candidate in candidates:
            print(f"  #{candidate.number:<3} score={candidate.score:<6} {candidate.title}   shared: {candidate.shared_terms[:5]}")

    print(f"\nDuplicate agent on #{number}:")
    print_record(check_duplicate(number))
