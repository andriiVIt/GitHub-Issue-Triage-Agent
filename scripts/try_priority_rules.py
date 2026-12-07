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
