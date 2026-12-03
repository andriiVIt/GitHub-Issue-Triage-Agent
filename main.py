"""Command line entry point for the GitHub Issue Triage Agent.

    python main.py triage 3          Triage one issue
    python main.py duplicate 2       Check if an issue duplicates an earlier one
    python main.py newest 5          Triage the 5 newest open issues and write a Markdown report
"""
import argparse

from scripts.show import print_record
from triage_agent.runner import check_duplicate, run_triage, triage_newest


def main() -> None:
    parser = argparse.ArgumentParser(description="GitHub Issue Triage Agent")
    commands = parser.add_subparsers(dest="command", required=True)

    triage = commands.add_parser("triage", help="Triage one issue")
    triage.add_argument("issue", type=int, help="Issue number, e.g. 3")

    duplicate = commands.add_parser("duplicate", help="Check if an issue is a duplicate of an earlier one")
    duplicate.add_argument("issue", type=int, help="Issue number, e.g. 2")

    newest = commands.add_parser("newest", help="Triage the newest open issues")
    newest.add_argument("limit", type=int, nargs="?", default=5, help="How many issues (default 5)")

    args = parser.parse_args()

    if args.command == "triage":
        print_record(run_triage(f"Triage issue #{args.issue}.", name=f"issue-{args.issue}"))
    elif args.command == "duplicate":
        print_record(check_duplicate(args.issue))
    elif args.command == "newest":
        records, report_path = triage_newest(args.limit)
        print(report_path.read_text(encoding="utf-8"))
        print(f"\nReport saved to: {report_path}")
        print("Logs:", ", ".join(record.log_file for record in records))


if __name__ == "__main__":
    main()
