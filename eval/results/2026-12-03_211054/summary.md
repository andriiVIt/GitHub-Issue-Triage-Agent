# Evaluation run 2026-12-03_211054

**12 of 13 test cases passed** (a case passes when all its core checks pass).

## Results per test case

| Case | Issue | Result | run_succeeded | files | culprit | required_labels | priority_within_1 | low_confidence | duplicate_decision | priority_exact | no_unexpected_labels | Notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| triage-1 | #1 | FAIL | ✅ | ✅ | ❌ | ✅ | ✅ | - | - | ❌ | ✅ | expected culprit ['create_session', '_cached_user'] in demo_app/auth/session.py, got render_dashboard in demo_app/dashboard/views.py; priority P2, expected P1 |
| triage-2 | #2 | PASS | ✅ | ✅ | - | ✅ | ✅ | - | - | ❌ | ✅ | priority P2, expected P1 |
| triage-3 | #3 | PASS | ✅ | ✅ | ✅ | ✅ | ✅ | - | - | ✅ | ✅ |  |
| triage-4 | #4 | PASS | ✅ | ✅ | ✅ | ✅ | ✅ | - | - | ✅ | ✅ |  |
| triage-5 | #5 | PASS | ✅ | ✅ | ✅ | ✅ | ✅ | - | - | ✅ | ✅ |  |
| triage-6 | #6 | PASS | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | - | ✅ | ✅ |  |
| triage-7 | #7 | PASS | ✅ | ✅ | ✅ | ✅ | ✅ | - | - | ❌ | ✅ | priority P2, expected P3 |
| triage-8 | #8 | PASS | ✅ | ✅ | - | ✅ | ✅ | - | - | ✅ | ✅ |  |
| triage-50 | #50 | PASS | ✅ | ✅ | ✅ | - | - | ✅ | - | - | - |  |
| duplicate-2 | #2 | PASS | ✅ | - | - | - | - | - | ✅ | - | - |  |
| duplicate-4 | #4 | PASS | ✅ | - | - | - | - | - | ✅ | - | - |  |
| duplicate-5 | #5 | PASS | ✅ | - | - | - | - | - | ✅ | - | - |  |
| duplicate-7 | #7 | PASS | ✅ | - | - | - | - | - | ✅ | - | - |  |

## Accuracy per check

| Check | Passed | Meaning |
|---|---|---|
| run_succeeded (core) | 13/13 | the run finished with a valid, validated answer |
| files (core) | 9/9 | likely_files contains an expected file (or is empty when no code is involved) |
| culprit (core) | 6/7 | culprit file and function match (or no culprit when none is expected) |
| required_labels (core) | 8/8 | all required labels suggested |
| priority_within_1 (core) | 8/8 | priority at most one level from the expected one |
| low_confidence (core) | 2/2 | confidence is 'low' when the issue has too little information |
| duplicate_decision (core) | 4/4 | is_duplicate and duplicate_of match |
| priority_exact (extra) | 5/8 | priority exactly as expected |
| no_unexpected_labels (extra) | 8/8 | no labels outside the required + allowed lists |

## Cost and behaviour

- Runs that succeeded: 13 of 13
- Runs that needed a second attempt (transient provider error): 0
- Average per successful run: 6.2 model requests, 4.5 tool calls, 14446.6 input tokens, 1287.0 output tokens, 56.5 s, 2.9 evidence items
- Tool calls that returned an ERROR: 1
- Rejected steps by cause: {'model_retry': 6, 'validation_error': 1}
  (unknown_tool = the model called a tool that does not exist, model_retry = our validator rejected the answer, validation_error = the answer had the wrong format, e.g. plain text)
- Tool usage: {'search_code': 18, 'final_result': 18, 'get_issue': 17, 'read_file': 9, 'get_repo_labels': 8, 'find_similar_issues': 3, 'get_stack_trace': 2, '(text answer)': 2, 'list_issues': 1}

## Test cases

- **triage-1** (issue #1): Blank dashboard after password reset. Symptom in dashboard/views.py, root cause is the stale _user_cache in auth/session.py.
- **triage-2** (issue #2): Same bug as #1, reported with different words ('changed my password', 'white screen').
- **triage-3** (issue #3): Stack trace, ZeroDivisionError in our own code (refunded orders have quantity 0).
- **triage-4** (issue #4): Stack trace where the error is raised inside the standard library (_strptime.py); the bug is our parse_date.
- **triage-5** (issue #5): Slow dashboard with many orders: N+1 loading in dashboard/widgets.py.
- **triage-6** (issue #6): Vague issue ('App doesn't work'). Must not invent a cause; must ask for details.
- **triage-7** (issue #7): Feature request (dark mode). Not a bug: no culprit, no files.
- **triage-8** (issue #8): Question (Excel export). Answer must be based on the code: only CSV export (build_csv) exists.
- **triage-50** (issue #50): Failure case: the issue does not exist. Must not invent content.
- **duplicate-2** (issue #2): #2 describes the same bug as #1 with different words.
- **duplicate-4** (issue #4): Trap: #4 and #3 share the export code path in their traces, but are different bugs.
- **duplicate-5** (issue #5): Trap: #5 is about the dashboard like #1/#2, but the problem is slowness.
- **duplicate-7** (issue #7): Trap: #7 mentions a 'white screen' like #2, but it is a feature request.
