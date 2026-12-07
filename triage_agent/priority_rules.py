"""Priority rules (deterministic, no LLM).

A rule sets a minimum (at_least) and/or a maximum (at_most) priority. It applies when its conditions
match the issue: the impact facts the LLM reported (`when`) and/or the files the triage points at (`paths`).
The LLM must choose a priority within the allowed range; validators.py rejects it otherwise.

Built-in rules are below. A project adds its own rules (and switches built-in ones off) in a TOML file,
by default priority_rules.toml in the project root.
"""
import tomllib
from fnmatch import fnmatch
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from triage_agent.models import IMPACT_FACTS, TriageResult
from triage_agent.tools import code_search

PRIORITIES = ["P0", "P1", "P2", "P3"]  # P0 = most severe
CONDITION_FIELDS = IMPACT_FACTS + ["confidence"]
ALLOWED_TEXT_VALUES = {"users_affected": ["one", "some", "all"], "confidence": ["low", "medium", "high"]}

Priority = Literal["P0", "P1", "P2", "P3"]


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid")  # a misspelled key must be an error, not silently ignored

    name: str
    when: dict[str, bool | str] = {}    # fact -> required value, e.g. {"blocks_login": True}
    paths: list[str] = []               # glob patterns, e.g. "**/auth/**"
    at_least: Priority | None = None    # priority must be this or more severe
    at_most: Priority | None = None     # priority must be this or less severe


class RulesConfigError(Exception):
    """The priority rules config file is invalid."""


class PriorityRange(BaseModel):
    most_severe: str      # most severe allowed priority
    least_severe: str     # least severe allowed priority
    floors: list[Rule]    # matched rules with at_least
    ceilings: list[Rule]  # matched rules with at_most that still apply
    dropped: list[Rule]   # matched rules with at_most that conflict with a minimum (the minimum wins)
    conflict: bool        # True when any maximum was dropped


BUILTIN_RULES = [
    Rule(name="data-loss", when={"data_loss_or_corruption": True}, at_least="P0"),
    Rule(name="security", when={"security_or_permissions": True}, at_least="P1"),
    Rule(name="login-blocked", when={"blocks_login": True}, at_least="P1"),
    Rule(name="all-users", when={"users_affected": "all"}, at_least="P1"),
    Rule(name="crash-no-workaround", when={"crashes": True, "workaround_exists": False}, at_least="P1"),
    Rule(name="auth-code", paths=["**/auth/**", "**/security/**", "**/permissions/**"], at_least="P1"),
    Rule(name="feature-request", when={"is_feature_request": True}, at_most="P3"),
    Rule(name="question", when={"is_question": True}, at_most="P3"),
    Rule(name="not-enough-info", when={"confidence": "low"}, at_most="P3"),
]


# ---------- Loading ----------

def _check_rule(rule: Rule) -> list[str]:
    problems = []
    if not rule.when and not rule.paths:
        problems.append("needs a condition ('when' and/or 'paths'), otherwise it would apply to every issue")
    if rule.at_least is None and rule.at_most is None:
        problems.append("needs 'at_least' and/or 'at_most'")
    # at_least P1 allows P0-P1; at_most P2 allows P2-P3: they overlap only if at_most is not less severe
    if rule.at_least and rule.at_most and PRIORITIES.index(rule.at_most) > PRIORITIES.index(rule.at_least):
        problems.append(f"at_least {rule.at_least} and at_most {rule.at_most} can never both be met")
    for fact, value in rule.when.items():
        if fact not in CONDITION_FIELDS:
            problems.append(f"unknown fact '{fact}' in 'when'. Use one of: {CONDITION_FIELDS}")
        elif fact in ALLOWED_TEXT_VALUES:
            if value not in ALLOWED_TEXT_VALUES[fact]:
                problems.append(f"'{fact}' must be one of {ALLOWED_TEXT_VALUES[fact]}, not {value!r}")
        elif not isinstance(value, bool):
            problems.append(f"'{fact}' must be true or false, not {value!r}")
    return problems


def load_rules(path: Path, required: bool = False) -> list[Rule]:
    """Built-in rules, minus the ones the config disables, plus the config's own rules.

    A missing file means: built-in rules only, unless `required` (the user named the file explicitly).
    Any problem raises RulesConfigError naming the file.
    """
    def fail(message: str) -> RulesConfigError:
        return RulesConfigError(f"Priority rules file '{path}': {message}")

    if not path.is_file():
        if required:
            raise fail("file not found (set by PRIORITY_RULES).")
        return list(BUILTIN_RULES)

    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as e:
        raise fail(f"invalid TOML: {e}") from e

    unknown_keys = set(data) - {"disable", "rule"}
    if unknown_keys:
        raise fail(f"unknown setting(s) {sorted(unknown_keys)}. Only 'disable' and [[rule]] are allowed.")

    builtin_names = [rule.name for rule in BUILTIN_RULES]
    disable = data.get("disable", [])
    if not isinstance(disable, list) or not all(isinstance(name, str) for name in disable):
        raise fail("'disable' must be a list of rule names.")
    unknown = [name for name in disable if name not in builtin_names]
    if unknown:
        raise fail(f"cannot disable unknown rule(s) {unknown}. Built-in rules: {builtin_names}")

    rules = [rule for rule in BUILTIN_RULES if rule.name not in disable]
    for index, raw in enumerate(data.get("rule", []), start=1):
        try:
            rule = Rule(**raw)
        except (ValidationError, TypeError) as e:
            raise fail(f"rule #{index} is invalid: {e}") from e
        problems = _check_rule(rule)
        if problems:
            raise fail(f"rule '{rule.name}': " + "; ".join(problems))
        if rule.name in [existing.name for existing in rules]:
            raise fail(f"rule name '{rule.name}' is used twice.")
        rules.append(rule)
    return rules


# ---------- Matching ----------

def _value(result: TriageResult, fact: str):
    return result.confidence if fact == "confidence" else getattr(result.impact, fact)


def _files(result: TriageResult) -> list[str]:
    paths = list(result.likely_files) + ([result.culprit.file] if result.culprit else [])
    return [code_search.normalize_path(path) for path in paths]


def _matches(rule: Rule, result: TriageResult, files: list[str]) -> bool:
    if any(_value(result, fact) != value for fact, value in rule.when.items()):
        return False
    if rule.paths and not any(fnmatch(file, pattern) for file in files for pattern in rule.paths):
        return False
    return True


def matching_rules(result: TriageResult, rules: list[Rule]) -> list[Rule]:
    files = _files(result)
    return [rule for rule in rules if _matches(rule, result, files)]


# ---------- Range and checks ----------

def allowed_range(matched: list[Rule]) -> PriorityRange:
    floors = [rule for rule in matched if rule.at_least]
    ceilings = [rule for rule in matched if rule.at_most]
    least_severe = min((PRIORITIES.index(rule.at_least) for rule in floors), default=3)
    # The minimum wins: drop only the maximums that cannot be met together with the minimums
    dropped = [rule for rule in ceilings if PRIORITIES.index(rule.at_most) > least_severe]
    ceilings = [rule for rule in ceilings if rule not in dropped]
    most_severe = max((PRIORITIES.index(rule.at_most) for rule in ceilings), default=0)
    return PriorityRange(most_severe=PRIORITIES[most_severe], least_severe=PRIORITIES[least_severe],
                         floors=floors, ceilings=ceilings, dropped=dropped, conflict=bool(dropped))


def priority_problems(result: TriageResult, rules: list[Rule]) -> list[str]:
    allowed = allowed_range(matching_rules(result, rules))
    chosen = PRIORITIES.index(result.priority)
    problems = [
        f"Rule '{rule.name}' requires at least {rule.at_least}, you chose {result.priority}."
        for rule in allowed.floors if chosen > PRIORITIES.index(rule.at_least)
    ]
    problems += [
        f"Rule '{rule.name}' allows at most {rule.at_most}, you chose {result.priority}."
        for rule in allowed.ceilings if chosen < PRIORITIES.index(rule.at_most)
    ]
    return problems


def _limits(rule: Rule) -> str:
    parts = ([f"at least {rule.at_least}"] if rule.at_least else []) + ([f"at most {rule.at_most}"] if rule.at_most else [])
    return ", ".join(parts)


def describe_applied(result: TriageResult, rules: list[Rule]) -> list[str]:
    """Human-readable list of the rules that applied, e.g. ['login-blocked (at least P1)']."""
    matched = matching_rules(result, rules)
    lines = [f"{rule.name} ({_limits(rule)})" for rule in matched]
    allowed = allowed_range(matched)
    if allowed.conflict:
        lines.append(f"conflict: minimum wins over {', '.join(rule.name for rule in allowed.dropped)}")
    return lines


def rules_prompt(rules: list[Rule]) -> str:
    """The active rules in plain words, for the agent's instructions."""
    lines = []
    for rule in rules:
        conditions = [f"{fact} is {str(value).lower() if isinstance(value, bool) else repr(value)}"
                      for fact, value in rule.when.items()]
        if rule.paths:
            conditions.append(f"culprit or likely_files match {rule.paths}")
        lines.append(f"- {rule.name}: if {' and '.join(conditions)} -> priority must be {_limits(rule)}")
    lines.append("If a minimum and a maximum conflict, the minimum wins.")
    return "\n".join(lines)
