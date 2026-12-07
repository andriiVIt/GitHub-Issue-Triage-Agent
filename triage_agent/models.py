from typing import Literal

from pydantic import BaseModel, Field
from pydantic.json_schema import SkipJsonSchema


class Evidence(BaseModel):
    """One fact the triage is based on, with the place it comes from."""

    source: str = Field(
        description="Where the fact comes from: 'issue #N' for the issue text, "
        "or a file path such as 'demo_app/auth/session.py'."
    )
    line: int | None = Field(
        default=None, description="Line number in the file. Required for files, empty for issues."
    )
    snippet: str = Field(
        description="Short text copied exactly from the issue or from the code line "
        "(without the 'N: ' line number prefix)."
    )


class Culprit(BaseModel):
    """The code most likely responsible for the problem."""

    file: str = Field(description="File path, e.g. 'demo_app/reports/export.py'.")
    function: str = Field(description="Name of the function, e.g. 'format_row'.")
    line: int = Field(description="Line number of the problematic code.")


class Impact(BaseModel):
    """Facts about the impact of the issue. The priority rules are applied to these facts."""

    users_affected: Literal["one", "some", "all"] = Field(description="How many users hit the problem.")
    blocks_login: bool = Field(description="Users cannot log in or stay logged in.")
    security_or_permissions: bool = Field(
        description="Authorization, access control, leaked data or a security hole is involved."
    )
    data_loss_or_corruption: bool = Field(description="Data is lost, wrong or corrupted.")
    crashes: bool = Field(description="An exception or crash, not just wrong output.")
    workaround_exists: bool = Field(description="The user can get what they need another way.")
    is_feature_request: bool = Field(description="The issue asks for something new, not a bug fix.")
    is_question: bool = Field(description="The issue asks how something works.")
    cited: dict[str, list[int]] = Field(
        description="For every fact that is true (and users_affected 'all'), the 1-based numbers of the "
        'evidence items that support it, e.g. {"blocks_login": [1]}.'
    )


# The fact names the priority rules can use (every Impact field except 'cited')
IMPACT_FACTS: list[str] = [name for name in Impact.model_fields if name != "cited"]


class TriageResult(BaseModel):
    """Triage of a single GitHub issue."""

    issue_number: int
    summary: str = Field(description="1-2 sentence summary of the problem, using only facts from the issue.")
    component: str = Field(
        description="Likely area of the codebase, e.g. 'authentication', 'dashboard', 'reports'."
    )
    likely_files: list[str] = Field(
        description="Source files most likely involved, as returned by the code tools. Empty if no code is relevant."
    )
    culprit: Culprit | None = Field(
        default=None,
        description="The function most likely responsible. Leave empty if it cannot be determined from the code.",
    )
    root_cause: str = Field(
        description="Why the problem happens, based on the code you read. Say 'unknown' if you could not find it."
    )
    labels: list[str] = Field(description="Labels to apply. Only labels that exist in the repository.")
    priority: Literal["P0", "P1", "P2", "P3"] = Field(
        description="P0 = critical, many users blocked or data loss. "
        "P1 = important feature broken. P2 = normal bug or minor feature. P3 = low impact or cosmetic."
    )
    questions_for_reporter: list[str] = Field(
        description="Information missing from the issue that a maintainer needs to reproduce or fix it."
    )
    maintainer_reply: str = Field(description="Short, polite reply the maintainer can post on the issue.")
    evidence: list[Evidence] = Field(
        description="The facts this triage is based on: quotes from the issue and from the code."
    )
    confidence: Literal["low", "medium", "high"] = Field(
        description="How confident you are in this triage, given the evidence."
    )
    impact: Impact = Field(description="Facts about the impact, each true fact backed by evidence.")
    # Filled in by our code after validation (the priority rules that applied); hidden from the LLM
    applied_rules: SkipJsonSchema[list[str]] = []


class DuplicateResult(BaseModel):
    """Decision whether an issue is a duplicate of an earlier issue."""

    issue_number: int
    is_duplicate: bool
    duplicate_of: int | None = Field(
        default=None, description="The earlier issue this one duplicates. Empty if it is not a duplicate."
    )
    related_issues: list[int] = Field(
        description="Issues that are similar (same page, feature or code) but describe a different problem."
    )
    candidates_checked: list[int] = Field(description="All issues you actually read and compared.")
    symptoms_comparison: str = Field(description="Are the symptoms the same? What does the user see in each issue?")
    code_comparison: str = Field(description="Are the same files/functions involved? Based on the code tools.")
    error_comparison: str = Field(description="Are the error messages or exceptions the same? 'none' if no errors.")
    reasoning: str = Field(description="Short explanation of the decision.")
    evidence: list[Evidence] = Field(description="Quotes from the issues and the code that support the decision.")
    confidence: Literal["low", "medium", "high"]
