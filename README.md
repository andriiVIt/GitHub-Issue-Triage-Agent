# GitHub Issue Triage Agent

An AI agent that helps open-source maintainers **triage GitHub issues**. It reads an issue, inspects the repository's code and earlier issues, and suggests what to do next: likely area of the code, the function that is most likely responsible, labels, priority, questions for the reporter and a ready-to-post reply.

Every answer is **grounded**: the agent must quote the issue text and the code it relies on, and deterministic Python code checks those quotes, files, functions and labels before the answer is accepted.

Built with [PydanticAI](https://ai.pydantic.dev/), the GitHub REST API and `openai/gpt-oss-120b` on [Groq](https://groq.com/) (free tier).

> Final project for *Machine Learning, Fall 2026* (PBSW, SEA).

---

## Contents

- [What it can do](#what-it-can-do)
- [Quick start](#quick-start)
- [Usage](#usage)
- [How it works](#how-it-works)
- [Tools](#tools)
- [Deterministic validation](#deterministic-validation)
- [Priority rules](#priority-rules)
- [Failure handling](#failure-handling)
- [Logging](#logging)
- [Evaluation](#evaluation)
- [Project structure](#project-structure)
- [Configuration](#configuration)
- [Limitations](#limitations)

---

## What it can do

| Task | Command |
|---|---|
| Triage one issue: likely files, culprit function, root cause, labels, priority, questions, reply | `python main.py triage 1` |
| Find the function responsible for a **stack trace**, also when the error is raised inside a library | `python main.py triage 4` |
| Decide whether an issue is a **duplicate** of an earlier one (comparing symptoms, code and error messages) | `python main.py duplicate 2` |
| Triage the **N newest open issues** and write a Markdown report | `python main.py newest 5` |

The repository contains its own test material: a small demo web app with **planted bugs** (`demo_app/`) and **issues #1–#8** in this repository's issue tracker that report those bugs. So you can run the agent right after cloning.

---

## Quick start

### 1. Requirements

- **Python 3.11 or newer** (developed and tested with Python 3.14)
- **Git**
- A free **Groq API key**
- A **GitHub token** with read-only access

### 2. Clone and install

```bash
git clone https://github.com/andriiVIt/GitHub-Issue-Triage-Agent.git
cd GitHub-Issue-Triage-Agent
```

Create and activate a virtual environment:

```powershell
# Windows (PowerShell)
python -m venv .venv
.venv\Scripts\activate
```

```bash
# macOS / Linux
python3 -m venv .venv
source .venv/bin/activate
```

Install the dependencies (versions are pinned in `requirements.txt`):

```bash
pip install -r requirements.txt
```

### 3. Get the two keys

**Groq API key (free, no credit card):**
1. Sign up at [console.groq.com](https://console.groq.com/)
2. Go to **API Keys** → **Create API Key** and copy the key (`gsk_...`)

**GitHub token (read-only):**
1. GitHub → your avatar → **Settings** → **Developer settings** → **Personal access tokens** → **Fine-grained tokens** → **Generate new token**
2. Repository access: **Public repositories** is enough for this repository. For your own repository choose **Only select repositories**
3. Repository permissions: **Issues → Read-only**, **Contents → Read-only**
4. Generate and copy the token (`github_pat_...`)

The agent only **reads** from GitHub. A read-only token means that even a leaked token cannot change anything.

### 4. Configure

Copy the template and fill in your keys:

```powershell
# Windows
copy .env.example .env
```

```bash
# macOS / Linux
cp .env.example .env
```

`.env`:

```env
GITHUB_TOKEN=github_pat_...
GROQ_API_KEY=gsk_...
GITHUB_REPO=andriiVIt/GitHub-Issue-Triage-Agent
CODE_ROOT=demo_app
PYDANTIC_AI_NO_BANNER=1
```

`.env` is listed in `.gitignore`, so your keys are never committed.

### 5. Check the setup

```bash
python -m scripts.check_setup
```

Expected output:

```text
GITHUB_TOKEN: OK
GROQ_API_KEY: OK
LLM answer: Hello! ...
```

### 6. Run the agent

```bash
python main.py triage 4
```

> **Always run commands from the project root** (the folder that contains `main.py`). Scripts in `scripts/` are started with `python -m scripts.<name>`, without `.py`.

---

## Usage

```text
python main.py --help

usage: main.py [-h] {triage,duplicate,newest} ...

  triage      Triage one issue
  duplicate   Check if an issue is a duplicate of an earlier one
  newest      Triage the newest open issues
```

### Triage one issue

```bash
python main.py triage 4
```

The console shows every step of the agent, the final answer and the cost of the run:

```text
Agent steps:
  -> get_issue({"number": 4})
  -> get_repo_labels({})
  -> get_stack_trace({"issue_number": 4})
  -> read_file({"path": "demo_app/reports/filters.py", "start_line": 1, "end_line": 30})
  -> final_result({...})

RESULT:
{
  "issue_number": 4,
  "summary": "Filtering the orders report with dates in DD/MM/YYYY format raises a ValueError ...",
  "component": "reports",
  "likely_files": ["demo_app/reports/filters.py"],
  "culprit": {"file": "demo_app/reports/filters.py", "function": "parse_date", "line": 8},
  "root_cause": "parse_date uses a hard-coded DATE_FORMAT of \"%Y-%m-%d\", which does not match ...",
  "labels": ["bug", "area: reports"],
  "priority": "P2",
  "questions_for_reporter": [],
  "maintainer_reply": "Thanks for reporting! ...",
  "evidence": [
    {"source": "issue #4", "line": null,
     "snippet": "ValueError: time data '01/11/2026' does not match format '%Y-%m-%d'"},
    {"source": "demo_app/reports/filters.py", "line": 8,
     "snippet": "return datetime.strptime(value, DATE_FORMAT)"}
  ],
  "confidence": "high"
}

requests=5 tool_calls=4 input_tokens=11969 output_tokens=944 attempts=1 time=18.4s
Log saved to: logs/2026-12-03_131440_triage_issue-4.json
```

Note that the error in issue #4 is raised inside Python's standard library (`_strptime.py`), but the agent correctly names **our** function `parse_date` as the culprit.

### Check for a duplicate

```bash
python main.py duplicate 2
```

Returns `is_duplicate`, `duplicate_of`, `related_issues` (similar but different problems), a comparison of **symptoms**, **affected code** and **error messages**, the reasoning and quotes from both issues.

### Triage the newest issues

```bash
python main.py newest 5
```

Triages the 5 newest open issues one by one and writes a Markdown report to `logs/<time>_newest-5.md`:

```markdown
| Issue | Priority | Labels | Component | Culprit | Confidence |
|---|---|---|---|---|---|
| #8 | P3 | question, enhancement | reports | - | high |
| #7 | P3 | enhancement, accessibility | dashboard | - | low |
| #6 | P3 | needs more info | - | - | low |
| #5 | P2 | performance, area: dashboard, bug | dashboard | `demo_app/dashboard/widgets.py:12` order_summary | high |
| #4 | P2 | bug, area: reports | reports | `demo_app/reports/filters.py:8` parse_date | high |
```

followed by the root cause, questions and suggested reply for each issue.

> On Groq's free tier this can take a few minutes: the agent automatically waits when the tokens-per-minute limit is reached.

---

## How it works

```mermaid
flowchart TD
    U[main.py / scripts] --> R[runner.py<br/>run, retry, log]
    R --> A1[triage_agent<br/>TriageResult]
    R --> A2[duplicate_agent<br/>DuplicateResult]
    A1 & A2 <--> LLM[(LLM<br/>gpt-oss-120b on Groq)]
    A1 & A2 --> T[toolset.py<br/>9 tools]
    T --> GH[GitHub REST API<br/>issues, labels]
    T --> CODE[demo_app/<br/>source code]
    T --> P[stack trace parser<br/>similarity ranking]
    A1 & A2 --> V{validators.py<br/>deterministic checks}
    V -- problems found --> LLM
    V -- valid --> R
    R --> L[(logs/*.json)]
```

1. **The LLM decides what to look at.** It gets the task, the instructions and the descriptions of 9 tools, and calls tools one by one: read the issue, parse the stack trace, search the code, read a file.
2. **Tools are plain Python.** They fetch data from GitHub and from the code, parse stack traces and rank similar issues. The LLM never touches GitHub or the file system directly: it can only ask, and our code executes.
3. **The answer is a typed Pydantic model** (`TriageResult` or `DuplicateResult`), not free text.
4. **Deterministic validators check the answer** before it is accepted: do the files, functions, labels and issues exist, and are the quotes really in the issue or the code? If not, the problems are sent back to the LLM (`ModelRetry`) and it must fix its answer.
5. **Every run is logged** to a JSON file, including every tool call, every rejected step and the token usage.

**Design principle:** *deterministic code controls, checks and orchestrates; the LLM solves one bounded reasoning task at a time.* For example, `newest 5` is a plain Python loop that starts one agent run per issue, instead of one big LLM conversation about five issues.

Two agents share the same toolset:

| Agent | Task | Output |
|---|---|---|
| `triage_agent` | Triage one issue | `TriageResult`: summary, component, likely_files, culprit, root_cause, labels, priority, questions_for_reporter, maintainer_reply, evidence, confidence |
| `duplicate_agent` | Is this a duplicate of an earlier issue? | `DuplicateResult`: is_duplicate, duplicate_of, related_issues, candidates_checked, symptoms/code/error comparison, reasoning, evidence, confidence |

---

## Tools

| Tool | What it does | Deterministic helper |
|---|---|---|
| `get_issue` | Title, body, labels and comments of an issue | GitHub API |
| `list_issues` | Newest issues (pull requests filtered out) | GitHub API |
| `search_issues` | Keyword search in issues | GitHub search API |
| `get_repo_labels` | All labels that exist in the repository | GitHub API |
| `find_similar_issues` | Ranks other issues by text similarity (TF-IDF + cosine similarity) | `tools/similarity.py` |
| `get_stack_trace` | Parses a Python traceback from an issue into frames; marks project vs. library frames; returns the deepest project frame; checks whether the code in the trace still matches the repository | `tools/stacktrace.py` |
| `list_code_files` | All source files the agent may read | `tools/code_search.py` |
| `search_code` | Case-insensitive search in the source code (file, line, text) | `tools/code_search.py` |
| `read_file` | Lines of a source file, with line numbers | `tools/code_search.py` |

Tool design choices:

- **Small tools with one job each**, returning compact Pydantic models instead of raw API JSON (less noise and fewer tokens for the LLM).
- **Docstrings are part of the prompt**: PydanticAI sends each tool's docstring and argument descriptions to the LLM, so they contain examples.
- **Expected problems become text**, not crashes: a missing issue or file returns `ERROR: ...`, so the LLM can react.
- **Hard limits**: max 30 search results, max 200 lines per `read_file`, max 20 listed issues.
- `get_stack_trace` takes an **issue number**, not the trace text, so the LLM cannot alter the trace and does not spend tokens copying it.

---

## Deterministic validation

`triage_agent/validators.py` contains no LLM. Every answer must pass these checks:

| Check | Rule |
|---|---|
| Labels | Every suggested label exists in the repository |
| Files | Every file in `likely_files` exists inside `CODE_ROOT` |
| Culprit | The file and line exist, and the function is actually defined (`def name(`) in that file |
| Evidence from issues | The quoted snippet appears **verbatim** in the issue text (whitespace and case ignored) |
| Evidence from code | The quoted snippet appears in the file within ±3 lines of the cited line |
| Reply | `maintainer_reply` does not @-mention anyone (posting it would notify that user) |
| Duplicates | `is_duplicate` and `duplicate_of` are consistent; `duplicate_of` is an **earlier** issue that the agent actually read; a duplicate has quotes from **both** issues; all mentioned issues exist |

All problems are collected and sent back to the LLM in one `ModelRetry` message; the model gets up to 3 attempts to fix its answer.

Two more deterministic steps support the LLM instead of checking it: the **stack trace parser** and the **TF-IDF similarity ranking**.

Run the validator tests (no LLM, no network):

```bash
python -m scripts.try_validator
```

---

## Priority rules

Priority is not left to the model's gut feeling. **Rules set a minimum and/or a maximum priority**; the model picks a priority inside that range, and the validator rejects any answer outside it (`ModelRetry`, naming the rule).

**1. The model reports impact facts.** `TriageResult.impact` contains:

| Fact | Meaning |
|---|---|
| `users_affected` | `one`, `some` or `all` |
| `blocks_login` | Users cannot log in or stay logged in |
| `security_or_permissions` | Authorization, access control, leaked data, security hole |
| `data_loss_or_corruption` | Data is lost, wrong or corrupted |
| `crashes` | An exception or crash, not just wrong output |
| `workaround_exists` | The user can get what they need another way |
| `is_feature_request` | Asks for something new, not a bug fix |
| `is_question` | Asks how something works |

Every fact that is true (and `users_affected = all`) must cite an evidence item in `impact.cited`, e.g. `{"blocks_login": [1]}`. The validator rejects uncited facts.

**2. Rules match facts and/or files.** A rule's `when` matches impact facts (and `confidence`); its `paths` are glob patterns matched against the validated `culprit.file` and `likely_files`.

**3. Built-in rules** (`triage_agent/priority_rules.py`):

| Name | Condition | Limit |
|---|---|---|
| `data-loss` | `data_loss_or_corruption` | at least P0 |
| `security` | `security_or_permissions` | at least P1 |
| `login-blocked` | `blocks_login` | at least P1 |
| `all-users` | `users_affected = all` | at least P1 |
| `crash-no-workaround` | `crashes` and not `workaround_exists` | at least P1 |
| `auth-code` | paths `**/auth/**`, `**/security/**`, `**/permissions/**` | at least P1 |
| `feature-request` | `is_feature_request` | at most P3 |
| `question` | `is_question` | at most P3 |
| `not-enough-info` | `confidence = low` | at most P3 |

"Touches the database" is covered by `data-loss`, not by a path rule: almost every bug goes through `db.py`, so a path rule would push too many issues up. A project can add one in its own rules file.

**4. Project rules** go in `priority_rules.toml` in the project root (another path: `PRIORITY_RULES` in `.env`). Without the file only the built-in rules apply; but if `PRIORITY_RULES` is set and the file is missing, the program stops with an error (probably a typo). A misspelled key inside a `[[rule]]` is also an error.

```toml
# Switch off built-in rules by name
disable = ["all-users"]

[[rule]]
name     = "billing code"
paths    = ["demo_app/billing/**"]
at_least = "P1"

[[rule]]
name    = "reports are low priority for us"
paths   = ["demo_app/reports/**"]
when    = { crashes = false }
at_most = "P2"
```

**Reading the limits:** P0 is the most important. `at_least = "P1"` means *at least as important as P1* (P0 or P1). `at_most = "P2"` means *no more important than P2* (P2 or P3). One rule can use both to set a band: `at_least = "P2"` + `at_most = "P1"` allows P1 or P2.

The file is checked at startup: an unknown fact, a bad priority, a rule without a condition or without a limit, a rule whose two limits cannot both be met (e.g. `at_least = "P1"` + `at_most = "P2"`), a duplicate name or an unknown name in `disable` stops the program with a clear error.

**5. Combining rules.** All matching minimums and maximums are combined. **If a minimum and a maximum conflict** (e.g. a feature request about the auth code), **the minimum wins**: being too cautious is safer than missing an important issue. Only the maximums that cannot be met are dropped; the others still apply.

After an answer passes, our code (not the LLM) fills `applied_rules`, e.g. `["login-blocked (at least P1)"]`. It is shown in the `newest` report, and the evaluation summary counts how often each rule fired and how many answers a priority rule rejected.

Known risks: the model can avoid a fact rule by saying the fact is false (path rules cannot be avoided); a vague issue (#6) may be pushed up by `all-users` if the model claims every user is affected.

Run the rule tests (no LLM, no network):

```bash
python -m scripts.try_priority_rules
```

The 111 checks cover:
- each demo issue #1–#8 as a realistic rule scenario: the priority expected in `eval/test_cases.json` is accepted and a typical wrong priority is rejected;
- every built-in rule on its own;
- several rules combined, including conflicts;
- project rules with paths, with facts, with both, and with a band;
- config file errors;
- the agent prompt, the `newest` report and the evaluation summary.

`try_validator` adds the evidence-citation checks for `impact`.

---

## Failure handling

| Situation | What happens |
|---|---|
| Issue or file does not exist, pull request instead of issue | Tool returns `ERROR: ...`; the agent reports it instead of inventing content |
| Request for a file outside the code folder (e.g. `../.env`) | `Access denied` (path traversal protection) |
| Paths written differently (`/srv/app/demo_app/...`, Windows paths) | Normalized to `demo_app/...` |
| LLM invents a file, function, label, line number or quote | Validator rejects the answer → `ModelRetry` (up to 3 times) |
| LLM calls a tool that does not exist (seen: `json`, `commentary`) | Rejected by PydanticAI, the model retries |
| LLM answers with plain text instead of a tool call | Rejected with a format error, the model retries |
| Groq tokens-per-minute limit (HTTP 429) | The Groq SDK waits as long as the server asks and retries (up to 8 times) |
| Temporary provider error (e.g. Groq `output_parse_failed`, 5xx, timeout) | The whole run is retried once after 15 s; the first error is kept in the log |
| Agent loops | Stopped after 20 model requests (`UsageLimits`) |
| Daily token limit during evaluation | Evaluation stops and prints a `--resume` command |
| One issue fails in `newest` or in the evaluation | Recorded as `FAILED`; the other issues continue |

---

## Logging

Every run writes one JSON file to `logs/` (ignored by git), named `<date>_<time>_<agent>_<name>.json`:

```json
{
  "run_id": "2026-12-03_130551_triage_issue-3",
  "agent": "triage",
  "question": "Triage issue #3.",
  "success": true,
  "attempts": 1,
  "failed_attempts": [],
  "output": { "...": "TriageResult" },
  "error": null,
  "steps": [
    {"tool": "get_issue", "args": {"number": 3}, "outcome": "success", "retry_cause": null, "result_preview": "..."},
    {"tool": "final_result", "args": {"...": "..."}, "outcome": "retried", "retry_cause": "model_retry",
     "result_preview": "Your answer has problems. Fix them:\n- Evidence from 'demo_app/reports/export.py' needs a line number."},
    {"tool": "final_result", "args": {"...": "..."}, "outcome": "success", "retry_cause": null, "result_preview": "Final result processed."}
  ],
  "requests": 9,
  "tool_calls": 6,
  "input_tokens": 16589,
  "output_tokens": 1090,
  "duration_seconds": 32.6
}
```

`outcome` is one of `success`, `error` (the tool returned `ERROR: ...`), `retried` (the step was rejected; `retry_cause` says why: `unknown_tool`, `model_retry` = our validator, `validation_error` = wrong format) or `no_result` (the run stopped before the step got a result). Failed runs are logged too, including all steps up to the failure.

---

## Evaluation

The agents are evaluated on **13 fixed test cases** (`eval/test_cases.json`) with known correct answers. The planted bugs in `demo_app/` make the ground truth objective.

| Case | Issue | What it tests |
|---|---|---|
| `triage-1` | #1 | Symptom in one file (`dashboard/views.py`), root cause in another (stale cache in `auth/session.py`) |
| `triage-2` | #2 | The same bug reported with different words |
| `triage-3` | #3 | Stack trace, `ZeroDivisionError` in our own code |
| `triage-4` | #4 | Stack trace raised inside the standard library; the bug is in our `parse_date` |
| `triage-5` | #5 | Performance problem (N+1 loading) |
| `triage-6` | #6 | Vague issue ("App doesn't work"): must not invent a cause, must ask for details |
| `triage-7` | #7 | Feature request: no culprit, no files |
| `triage-8` | #8 | Question about a feature: the answer must be based on the code |
| `triage-50` | #50 | Failure case: the issue does not exist |
| `duplicate-2` | #2 | Real duplicate of #1 with different wording |
| `duplicate-4` | #4 | Trap: shares the export code path with #3, but is a different bug |
| `duplicate-5` | #5 | Trap: same page (dashboard) as #1/#2, different problem |
| `duplicate-7` | #7 | Trap: says "white screen" like #2, but is a feature request |

**Scoring** (`triage_agent/scoring.py`) is deterministic. A case passes when all its **core checks** pass:

| Core check | Rule |
|---|---|
| `run_succeeded` | The run produced a valid, validated answer |
| `files` | `likely_files` contains an expected file (or is empty when no code is involved) |
| `culprit` | Culprit file and function match (or no culprit when none is expected) |
| `required_labels` | All required labels were suggested |
| `priority_within_1` | Priority is at most one level away from the expected one |
| `low_confidence` | Confidence is `low` when the issue has too little information |
| `duplicate_decision` | `is_duplicate` and `duplicate_of` match |

Two **extra checks** are reported but do not fail a case, because they are a matter of opinion even for humans: `priority_exact` and `no_unexpected_labels` (labels outside the required + allowed lists).

Besides correctness, the report measures behaviour: average model requests, tool calls, tokens and time per case, tool errors, rejected steps by cause (hallucinated tools, validator rejections, format errors), retried runs and tool usage.

### Run the evaluation

```bash
python -m scripts.run_eval                                   # all 13 test cases
python -m scripts.run_eval --only triage-3 duplicate-2       # selected cases
python -m scripts.run_eval --resume eval/results/<folder>    # continue a stopped run
python -m scripts.run_eval --rescore logs                    # score existing logs, no LLM calls
```

Each run creates a folder `eval/results/<date>_<time>/` with:

| File | Content |
|---|---|
| `summary.md` | PASS/FAIL per case, accuracy per check, cost and behaviour statistics |
| `use_cases.md` | Every test case with its **input prompt** and the agent's **final output** |
| `results.json` | The same data, machine-readable |
| `logs/` | The full JSON log of every case |

A full run takes about 10–20 minutes on Groq's free tier and uses most of its daily token limit (200K tokens for `gpt-oss-120b`).

### Results

> **These results predate the [priority rules](#priority-rules)**, and a new evaluation run is pending. The test cases are unchanged, so the new run will be compared directly with the numbers below, especially *priority exact* (5/8 before). Two things to watch in it:
> - `triage-4` now expects **P1** (it was P2 in the run below): issue #4 is a crash with no workaround reported, so `crash-no-workaround` requires at least P1. If the model does report the workaround (dates in YYYY-MM-DD work), no rule fires and it may still pick P2, which fails *priority exact* but passes *within one level*.
> - `triage-6` (vague issue) could be pushed up by `all-users` if the model claims every user is affected.

Latest run: [`eval/results/2026-12-03_211054/`](eval/results/2026-12-03_211054/) ([summary](eval/results/2026-12-03_211054/summary.md), [use cases with inputs and outputs](eval/results/2026-12-03_211054/use_cases.md), [logs](eval/results/2026-12-03_211054/logs/)).

**12 of 13 test cases passed. All 13 runs produced a valid, validated answer.**

| Check | Result |
|---|---|
| Run succeeded | 13/13 |
| Expected file in `likely_files` | 9/9 |
| Culprit file and function | 6/7 |
| Required labels | 8/8 |
| Priority within one level | 8/8 |
| Low confidence when information is missing | 2/2 |
| Duplicate decision | 4/4 (incl. all 3 traps) |
| Priority exact *(extra)* | 5/8 |
| No unexpected labels *(extra)* | 8/8 |

**Behaviour and cost** (average per run): 6.2 model requests, 4.5 tool calls, 14,400 input tokens, 1,300 output tokens, 2.9 evidence items, 57 s (most of it waiting for Groq's tokens-per-minute limit).

- The **validator rejected 6 answers** (`model_retry`); every time the model fixed its answer on the next attempt. One answer came as plain text instead of a tool call and was rejected for its format.
- No run needed a second attempt, and no hallucinated tool names occurred in this run (they did in earlier development runs).

**The one failure is the hardest case.** In `triage-1` the agent found the right files but named the *symptom* (`render_dashboard` in `views.py`, which returns an empty page) instead of the *root cause* (`create_session` reading a stale cache in `auth/session.py`). In an earlier development run the same case was solved correctly: telling symptom from cause across several files is where the model is least reliable.

**Priority** was always within one level, but the model tends to choose P2 (3 of 8 not exact). This is why priority is scored with a tolerance.

---

## Project structure

```text
GitHub-Issue-Triage-Agent/
├── main.py                      # command line entry point
├── requirements.txt             # pinned dependencies
├── .env.example                 # configuration template (copy to .env)
│
├── triage_agent/                # the agent
│   ├── config.py                # settings from .env
│   ├── agent.py                 # triage_agent + duplicate_agent: instructions, output types, validators
│   ├── toolset.py               # the 9 tools the LLM can call
│   ├── models.py                # TriageResult, DuplicateResult, Evidence, Culprit
│   ├── validators.py            # deterministic answer checks (no LLM)
│   ├── priority_rules.py        # built-in + project priority rules (no LLM)
│   ├── runner.py                # runs agents, retries transient errors, writes logs, batch triage
│   ├── report.py                # Markdown report for `newest`
│   ├── scoring.py               # evaluation scoring (no LLM)
│   ├── eval_report.py           # evaluation reports
│   └── tools/
│       ├── github.py            # GitHub REST API
│       ├── code_search.py       # list / search / read source files inside CODE_ROOT
│       ├── stacktrace.py        # Python stack trace parser
│       └── similarity.py        # TF-IDF similarity between issues
│
├── demo_app/                    # demo web app with planted bugs (the code the agent inspects)
│
├── eval/
│   ├── test_cases.json          # 13 fixed test cases with expected answers
│   └── results/                 # evaluation runs (summary, use cases, logs)
│
├── scripts/                     # helper scripts, run with python -m scripts.<name>
│   ├── check_setup.py           # checks keys and the LLM connection
│   ├── run_eval.py              # evaluation
│   ├── try_validator.py         # validator tests (no LLM, no network)
│   ├── try_priority_rules.py    # priority rules tests (no LLM, no network)
│   ├── try_code_search.py       # code tools test (no LLM)
│   ├── try_stacktrace.py        # stack trace parser test (no LLM)
│   ├── try_github.py            # GitHub tools test (no LLM)
│   ├── try_agent.py             # triage one or more issues
│   ├── try_duplicate.py         # similarity ranking + duplicate agent
│   └── show.py                  # console output helper
│
└── logs/                        # run logs (created automatically, not committed)
```

### The demo app and its planted bugs

`demo_app/` is a small, framework-independent web shop (login, password reset, dashboard, CSV report export). It does not need to run; it exists so the agent has real code to inspect. The code contains no comments that point at the bugs.

| Bug | Where | Reported in |
|---|---|---|
| Blank dashboard after password reset: `create_session` reads `session_version` from a stale cache | `auth/session.py` (symptom in `dashboard/views.py`) | #1, #2 |
| `ZeroDivisionError` in CSV export: refunded orders have quantity 0 | `reports/export.py`, `format_row` | #3 |
| Date filter crash: `parse_date` only accepts `YYYY-MM-DD` | `reports/filters.py`, `parse_date` | #4 |
| Slow dashboard: every order is loaded separately (N+1) | `dashboard/widgets.py`, `order_summary` | #5 |

Issues #6 (vague), #7 (feature request) and #8 (question) have no bug behind them.

> Do not reformat the files in `demo_app/`: the line numbers in the issues' stack traces and in the test cases must match the code.

---

## Configuration

All settings are read from `.env`:

| Variable | Required | Default | Meaning |
|---|---|---|---|
| `GITHUB_TOKEN` | yes | | GitHub token (Issues + Contents read-only) |
| `GROQ_API_KEY` | yes | | Groq API key |
| `GITHUB_REPO` | yes | | Repository whose issues are triaged, `owner/repo` |
| `CODE_ROOT` | no | `demo_app` | The only folder the agent may read code from |
| `MODEL_NAME` | no | `groq:openai/gpt-oss-120b` | Any PydanticAI model string |
| `PYDANTIC_AI_NO_BANNER` | no | | Set to `1` to hide PydanticAI's startup banner |
| `PRIORITY_RULES` | no | `priority_rules.toml` | Project priority rules file (see [Priority rules](#priority-rules)) |

**Using it on your own project:** set `GITHUB_REPO` to your repository, put (or clone) its source code inside this project folder and set `CODE_ROOT` to that folder's name. Note that the stack trace parser understands Python tracebacks only.

---

## Limitations

- **Groq free tier:** 8,000 tokens per minute and 200,000 per day for `gpt-oss-120b`. A single triage uses about 6,000–26,000 input tokens, because every model request resends the whole conversation, including the files read so far. Runs are slowed down by waiting, and a full evaluation uses most of a day's budget.
- **Non-determinism:** the same issue can be triaged with different steps and slightly different answers. Key facts (file, culprit, labels) were stable in our runs; priority and extra labels varied.
- **Not everything is verified:** quotes, files, functions, labels and duplicate rules are checked deterministically, but free-text fields (`summary`, `root_cause`, the comparison texts) are not. In one run the duplicate agent wrote a detail that was not in the issue.
- **Instructions are not always followed:** the agent sometimes skips steps it was asked to do (e.g. not looking at the code before answering a question), which the evaluation detects.
- **Priority is subjective:** in the evaluation before priority rules existed, the agent rated the CSV export crash as P2 where we expected P1, which is why priority is scored with a tolerance of one level. Priority is now limited by explicit rules (see [Priority rules](#priority-rules)); the evaluation results above predate them.
- **Scope:** Python stack traces only; plain text code search (no semantic search); duplicate candidates come from the 100 newest issues; the demo code base is small.
- **Read-only:** the agent suggests labels and replies but never writes to GitHub. A maintainer stays in the loop.

---

