"""Test the priority rules without calling the LLM or GitHub."""
import tempfile
from pathlib import Path

from triage_agent.models import Culprit, Impact, TriageResult
from triage_agent.priority_rules import (
    BUILTIN_RULES,
    RulesConfigError,
    allowed_range,
    describe_applied,
    load_rules,
    matching_rules,
    priority_problems,
)


def expect(name: str, condition: bool, detail: object = "") -> None:
    print(f"{'OK  ' if condition else 'FAIL'} {name}" + (f"  ({detail})" if not condition and detail != "" else ""))


def check(name: str, problems: list[str], expect_problems: bool) -> None:
    ok = bool(problems) == expect_problems
    print(f"{'OK  ' if ok else 'FAIL'} {name}")
    for problem in problems:
        print("       ->", problem)


def names(rules) -> list[str]:
    return [rule.name for rule in rules]


def make(priority: str = "P2", confidence: str = "high", culprit_file: str | None = None,
         likely_files: list[str] | None = None, **facts) -> TriageResult:
    impact = dict(users_affected="some", blocks_login=False, security_or_permissions=False,
                  data_loss_or_corruption=False, crashes=False, workaround_exists=False,
                  is_feature_request=False, is_question=False, cited={})
    impact.update(facts)
    return TriageResult(
        issue_number=1, summary="t", component="t",
        likely_files=likely_files or [],
        culprit=Culprit(file=culprit_file, function="f", line=1) if culprit_file else None,
        root_cause="t", labels=[], priority=priority, questions_for_reporter=[],
        maintainer_reply="t", evidence=[], confidence=confidence, impact=Impact(**impact),
    )


# ---------- Matching ----------

expect("login blocked matches only login-blocked",
       names(matching_rules(make(blocks_login=True), BUILTIN_RULES)) == ["login-blocked"],
       names(matching_rules(make(blocks_login=True), BUILTIN_RULES)))
expect("crash with workaround matches nothing",
       names(matching_rules(make(crashes=True, workaround_exists=True), BUILTIN_RULES)) == [])
expect("crash without workaround matches crash-no-workaround",
       "crash-no-workaround" in names(matching_rules(make(crashes=True), BUILTIN_RULES)))
expect("culprit in auth/ matches auth-code",
       "auth-code" in names(matching_rules(make(culprit_file="demo_app/auth/session.py"), BUILTIN_RULES)))
expect("absolute /srv path matches auth-code",
       "auth-code" in names(matching_rules(make(likely_files=["/srv/app/demo_app/auth/session.py"]), BUILTIN_RULES)))
expect("Windows path matches auth-code",
       "auth-code" in names(matching_rules(make(likely_files=["demo_app\\auth\\session.py"]), BUILTIN_RULES)))
expect("file outside auth/ does not match auth-code",
       "auth-code" not in names(matching_rules(make(likely_files=["demo_app/reports/export.py"]), BUILTIN_RULES)))
expect("low confidence matches not-enough-info",
       "not-enough-info" in names(matching_rules(make(confidence="low"), BUILTIN_RULES)))
expect("users_affected=all matches all-users",
       "all-users" in names(matching_rules(make(users_affected="all"), BUILTIN_RULES)))

# ---------- Range ----------

r = allowed_range(matching_rules(make(data_loss_or_corruption=True, blocks_login=True), BUILTIN_RULES))
expect("data loss + login blocked -> P0 only", (r.most_severe, r.least_severe, r.conflict) == ("P0", "P0", False), r)
r = allowed_range(matching_rules(make(is_feature_request=True), BUILTIN_RULES))
expect("feature request -> P3 only", (r.most_severe, r.least_severe) == ("P3", "P3"), r)
r = allowed_range(matching_rules(make(is_feature_request=True, culprit_file="demo_app/auth/session.py"), BUILTIN_RULES))
expect("conflict: minimum wins", (r.most_severe, r.least_severe, r.conflict) == ("P0", "P1", True), r)
r = allowed_range([])
expect("no rules -> any priority", (r.most_severe, r.least_severe) == ("P0", "P3"), r)

from triage_agent.priority_rules import Rule  # noqa: E402

partial = [Rule(name="a", paths=["x"], at_most="P2"), Rule(name="b", paths=["x"], at_most="P3"),
           Rule(name="c", paths=["x"], at_least="P2")]
r = allowed_range(partial)
expect("partial conflict: only the unmeetable maximum is dropped",
       (r.most_severe, r.least_severe, r.conflict, [rule.name for rule in r.ceilings]) == ("P2", "P2", True, ["a"]), r)

# ---------- Problems ----------

check("P2 with login blocked", priority_problems(make(blocks_login=True, priority="P2"), BUILTIN_RULES), True)
expect("message for a minimum",
       "Rule 'login-blocked' requires at least P1, you chose P2."
       in priority_problems(make(blocks_login=True, priority="P2"), BUILTIN_RULES))
expect("message for a maximum",
       "Rule 'feature-request' allows at most P3, you chose P2."
       in priority_problems(make(is_feature_request=True, priority="P2"), BUILTIN_RULES))
check("P1 with login blocked", priority_problems(make(blocks_login=True, priority="P1"), BUILTIN_RULES), False)
check("no rule matches", priority_problems(make(priority="P2"), BUILTIN_RULES), False)
check("conflict: P1 is accepted (maximum ignored)",
      priority_problems(make(is_feature_request=True, culprit_file="demo_app/auth/session.py", priority="P1"),
                        BUILTIN_RULES), False)

# ---------- applied_rules text ----------

expect("describe one rule",
       describe_applied(make(blocks_login=True, priority="P1"), BUILTIN_RULES) == ["login-blocked (at least P1)"],
       describe_applied(make(blocks_login=True, priority="P1"), BUILTIN_RULES))
conflict_lines = describe_applied(
    make(is_feature_request=True, culprit_file="demo_app/auth/session.py", priority="P1"), BUILTIN_RULES)
expect("describe a conflict", any(line.startswith("conflict:") for line in conflict_lines), conflict_lines)

# ---------- Loading the config file ----------

with tempfile.TemporaryDirectory() as folder:
    tmp = Path(folder)

    def write(text: str) -> Path:
        path = tmp / "rules.toml"
        path.write_text(text, encoding="utf-8")
        return path

    expect("missing file -> built-in rules", names(load_rules(tmp / "missing.toml")) == names(BUILTIN_RULES))
    try:
        load_rules(tmp / "missing.toml", required=True)
        expect("explicitly configured file that is missing -> error", False, "accepted")
    except RulesConfigError as e:
        expect("explicitly configured file that is missing -> error", "missing.toml" in str(e), e)
    rules = load_rules(write('disable = ["all-users"]\n'
                             '[[rule]]\nname = "billing"\npaths = ["demo_app/billing/**"]\nat_least = "P1"\n'))
    expect("disable + project rule", "all-users" not in names(rules) and "billing" in names(rules), names(rules))

    bad_configs = {
        "unknown fact": '[[rule]]\nname = "x"\nwhen = {is_urgent = true}\nat_least = "P1"\n',
        "bad priority": '[[rule]]\nname = "x"\npaths = ["a/**"]\nat_least = "P9"\n',
        "no limit": '[[rule]]\nname = "x"\npaths = ["a/**"]\n',
        "unknown disable": 'disable = ["no-such-rule"]\n',
        "no condition": '[[rule]]\nname = "x"\nat_least = "P1"\n',
        "impossible range": '[[rule]]\nname = "x"\npaths = ["a/**"]\nat_least = "P3"\nat_most = "P1"\n',
        "duplicate name": '[[rule]]\nname = "login-blocked"\npaths = ["a/**"]\nat_least = "P1"\n',
        "wrong value type": '[[rule]]\nname = "x"\nwhen = {users_affected = true}\nat_least = "P1"\n',
        "unknown top-level key": 'rules = []\n',
        "TOML syntax error": '[[rule]\nname = \n',
        "misspelled key in a rule": '[[rule]]\nname = "x"\nwhen = {crashes = true}\npahts = ["a/**"]\nat_least = "P0"\n',
    }
    for label, text in bad_configs.items():
        try:
            load_rules(write(text))
            expect(f"config rejected: {label}", False, "accepted")
        except RulesConfigError as e:
            expect(f"config rejected: {label}", "rules.toml" in str(e), e)

# ---------- Wiring into the agent ----------

from triage_agent.agent import RULES, TRIAGE_INSTRUCTIONS  # noqa: E402  (needs the .env settings)

expect("agent loaded the built-in rules (no priority_rules.toml in the repo)", names(RULES) == names(BUILTIN_RULES))
expect("rules are in the prompt", "login-blocked" in TRIAGE_INSTRUCTIONS)

# ---------- Reports ----------

from triage_agent.report import batch_markdown  # noqa: E402
from triage_agent.runner import RunRecord, ToolStep  # noqa: E402
from triage_agent.scoring import summarize  # noqa: E402


def record(output: dict | None, steps: list[ToolStep] = ()) -> RunRecord:
    return RunRecord(run_id="r", agent="triage", started_at="", duration_seconds=1.0, model="test",
                     question="Triage issue #1.", success=output is not None, attempts=1, failed_attempts=[],
                     output=output, error=None if output else "boom", steps=list(steps),
                     requests=1, tool_calls=0, input_tokens=0, output_tokens=0)


new_output = make(blocks_login=True, priority="P1").model_dump()
new_output["applied_rules"] = ["login-blocked (at least P1)", "conflict: minimum wins over question"]
old_output = {key: value for key, value in new_output.items() if key not in ("impact", "applied_rules")}
rejected = ToolStep(tool="final_result", args={}, outcome="retried", retry_cause="model_retry",
                    result_preview="Your answer has problems. Fix them:\n- Rule 'login-blocked' requires at least P1, you chose P2.")

summary = summarize([], {"new": record(new_output, [rejected]), "old": record(old_output)})
expect("summary counts rules fired (conflict lines skipped)",
       summary.get("rules_fired") == {"login-blocked": 1}, summary.get("rules_fired"))
expect("summary counts answers rejected by a priority rule", summary.get("priority_rule_retries") == 1,
       summary.get("priority_rule_retries"))

report = batch_markdown("t", [record(new_output), record(old_output)])
expect("report shows applied rules", "**Priority:** P1 (rules: login-blocked (at least P1)" in report)
expect("report handles logs without applied_rules", "(no rules applied)" in report)
