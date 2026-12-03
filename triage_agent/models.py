from typing import Literal

from pydantic import BaseModel, Field


class TriageResult(BaseModel):
    """Triage of a single GitHub issue."""

    issue_number: int
    summary: str = Field(description="1-2 sentence summary of the problem, using only facts from the issue.")
    component: str = Field(
        description="Likely area of the codebase, e.g. 'authentication', 'routing', 'dashboard UI'."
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
    confidence: Literal["low", "medium", "high"] = Field(
        description="How confident you are in this triage, given the available information."
    )