"""Run the evaluation: every test case in eval/test_cases.json, scored against the expected answers.

    python -m scripts.run_eval                          run all test cases (new folder in eval/results/)
    python -m scripts.run_eval --only triage-3 duplicate-2
    python -m scripts.run_eval --resume eval/results/2026-12-04_090000
                                                        continue a run: skip cases that already succeeded
    python -m scripts.run_eval --rescore logs           no LLM: score the newest existing logs in a folder

Every run writes into its folder: logs/ (one JSON per case), results.json, summary.md, use_cases.md.
"""
import argparse
import json
import re
import time
from datetime import datetime
from pathlib import Path

from triage_agent.agent import duplicate_agent, triage_agent
from triage_agent.config import PROJECT_ROOT
from triage_agent.eval_report import summary_markdown, use_cases_markdown
from triage_agent.runner import RunRecord, run_agent
from triage_agent.scoring import load_test_cases, question_for, score_case, summarize

RESULTS_DIR = PROJECT_ROOT / "eval" / "results"
PAUSE_BETWEEN_CASES = 10
AGENTS = {"triage": triage_agent, "duplicate": duplicate_agent}


def _show(path: Path) -> str:
    """Path relative to the project, for messages."""
    path = path.resolve()
    return path.relative_to(PROJECT_ROOT).as_posix() if path.is_relative_to(PROJECT_ROOT) else str(path)


def find_latest_logs(log_dir: Path) -> dict[tuple[str, int], RunRecord]:
    """Newest log per (agent, issue number) in a folder."""
    latest: dict[tuple[str, int], RunRecord] = {}
    for path in sorted(log_dir.glob("*.json")):  # names start with a timestamp, so sorted = oldest first
        try:
            record = RunRecord.model_validate_json(path.read_text(encoding="utf-8"))
        except ValueError:
            continue  # not a run log, or an old log format
        match = re.search(r"#(\d+)", record.question)
        if match:
            latest[(record.agent, int(match.group(1)))] = record
    return latest


def daily_limit_reached(record: RunRecord) -> bool:
    error = record.error or ""
    return "per day" in error or "(TPD)" in error or "(RPD)" in error


def write_reports(folder: Path, title: str, cases, records: dict[str, RunRecord | None]) -> None:
    scores = {case.id: score_case(case, records.get(case.id)) for case in cases}
    summary = summarize(list(scores.values()), {key: value for key, value in records.items() if value})

    (folder / "results.json").write_text(json.dumps({
        "title": title,
        "summary": summary,
        "scores": [score.model_dump() for score in scores.values()],
        "logs": {case_id: record.log_file if record else None for case_id, record in records.items()},
    }, indent=2), encoding="utf-8")
    (folder / "summary.md").write_text(summary_markdown(title, cases, list(scores.values()), summary), encoding="utf-8")
    (folder / "use_cases.md").write_text(use_cases_markdown(title, cases, records, scores), encoding="utf-8")

    print(f"\n{summary['passed']} of {summary['cases']} test cases passed.")
    for score in scores.values():
        print(f"  {'PASS' if score.passed else 'FAIL'}  {score.case_id:<12} {'; '.join(score.notes)}")
    print(f"\nReports written to {_show(folder)}/ (summary.md, use_cases.md, results.json)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate the triage agents on the fixed test cases.")
    parser.add_argument("--only", nargs="+", help="Only run these case ids, e.g. triage-3 duplicate-2")
    parser.add_argument("--resume", type=Path, help="Continue an earlier run folder, skipping succeeded cases")
    parser.add_argument("--rescore", type=Path, help="Score existing logs in this folder without calling the LLM")
    args = parser.parse_args()

    cases = load_test_cases()
    if args.only:
        cases = [case for case in cases if case.id in args.only]

    if args.rescore:
        source = args.rescore.resolve()
        log_dir = source / "logs" if (source / "logs").is_dir() else source
        latest = find_latest_logs(log_dir)
        records = {case.id: latest.get((case.kind, case.issue)) for case in cases}
        folder = RESULTS_DIR / f"{datetime.now():%Y-%m-%d_%H%M%S}_rescore"
        folder.mkdir(parents=True)
        write_reports(folder, f"Evaluation (re-scored from {_show(log_dir)})", cases, records)
        return

    folder = args.resume.resolve() if args.resume else RESULTS_DIR / f"{datetime.now():%Y-%m-%d_%H%M%S}"
    log_dir = folder / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)

    existing = find_latest_logs(log_dir)
    records: dict[str, RunRecord | None] = {}
    for index, case in enumerate(cases, start=1):
        previous = existing.get((case.kind, case.issue))
        if previous and previous.success:
            print(f"[{index}/{len(cases)}] {case.id}: already done, skipped")
            records[case.id] = previous
            continue

        print(f"[{index}/{len(cases)}] {case.id}: running ...", flush=True)
        record = run_agent(AGENTS[case.kind], question_for(case), name=case.id, log_dir=log_dir)
        records[case.id] = record
        print(f"    {'ok' if record.success else 'FAILED: ' + (record.error or '')[:150]}"
              f"  ({record.requests} requests, {record.duration_seconds}s)")

        if daily_limit_reached(record):
            print("\nThe provider's DAILY limit is reached. Stopping now; continue later with:")
            print(f"    python -m scripts.run_eval --resume {_show(folder)}")
            break
        if index < len(cases):
            time.sleep(PAUSE_BETWEEN_CASES)

    for case in cases:
        records.setdefault(case.id, existing.get((case.kind, case.issue)))
    write_reports(folder, f"Evaluation run {folder.name}", cases, records)


if __name__ == "__main__":
    main()
