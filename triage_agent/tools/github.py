import httpx
from pydantic import BaseModel

from triage_agent.config import GITHUB_REPO, GITHUB_TOKEN

API_URL = "https://api.github.com"


# ---------- Errors ----------

class GitHubError(Exception):
    """Our own error type, so the agent can tell GitHub problems apart from bugs in our code."""


# ---------- Models ----------

class Comment(BaseModel):
    author: str
    body: str


class Issue(BaseModel):
    number: int
    title: str
    body: str
    state: str
    labels: list[str]
    author: str
    created_at: str
    url: str
    comments: list[Comment] = []


class IssueSummary(BaseModel):
    """Short version of an issue, used in lists and search results."""
    number: int
    title: str
    state: str
    labels: list[str]
    created_at: str
    comments_count: int


# ---------- Helpers ----------

def _client() -> httpx.Client:
    return httpx.Client(
        base_url=API_URL,
        headers={
            "Authorization": f"Bearer {GITHUB_TOKEN}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
        timeout=20,
    )


def _to_summary(data: dict) -> IssueSummary:
    return IssueSummary(
        number=data["number"],
        title=data["title"],
        state=data["state"],
        labels=[label["name"] for label in data["labels"]],
        created_at=data["created_at"],
        comments_count=data["comments"],
    )


# ---------- Tools ----------

def get_issue(number: int, include_comments: bool = True) -> Issue:
    """Fetch one issue (with its comments) from the configured repository."""
    with _client() as client:
        response = client.get(f"/repos/{GITHUB_REPO}/issues/{number}")

        if response.status_code == 404:
            raise GitHubError(f"Issue #{number} does not exist in {GITHUB_REPO}.")
        response.raise_for_status()
        data = response.json()

        # GitHub's API treats pull requests as issues too, so filter them out
        if "pull_request" in data:
            raise GitHubError(f"#{number} is a pull request, not an issue.")

        comments: list[Comment] = []
        if include_comments and data["comments"] > 0:
            comments_response = client.get(
                f"/repos/{GITHUB_REPO}/issues/{number}/comments",
                params={"per_page": 20},
            )
            comments_response.raise_for_status()
            comments = [
                Comment(author=c["user"]["login"], body=c["body"] or "")
                for c in comments_response.json()
            ]

    return Issue(
        number=data["number"],
        title=data["title"],
        body=data["body"] or "",
        state=data["state"],
        labels=[label["name"] for label in data["labels"]],
        author=data["user"]["login"],
        created_at=data["created_at"],
        url=data["html_url"],
        comments=comments,
    )


def list_issues(state: str = "open", limit: int = 5) -> list[IssueSummary]:
    """List the newest issues in the repository (pull requests excluded)."""
    if state not in ("open", "closed", "all"):
        raise GitHubError(f"Invalid state '{state}'. Use open, closed or all.")

    with _client() as client:
        response = client.get(
            f"/repos/{GITHUB_REPO}/issues",
            params={
                "state": state,
                "sort": "created",
                "direction": "desc",
                # Ask for extra, because pull requests get filtered out below
                "per_page": min(limit * 2, 100),
            },
        )
        response.raise_for_status()

    issues = [item for item in response.json() if "pull_request" not in item]
    return [_to_summary(item) for item in issues[:limit]]


def search_issues(query: str, state: str = "all", limit: int = 10) -> list[IssueSummary]:
    """Search issues in the repository by keywords (title and body)."""
    q = f"repo:{GITHUB_REPO} is:issue {query}"
    if state in ("open", "closed"):
        q += f" state:{state}"

    with _client() as client:
        response = client.get("/search/issues", params={"q": q, "per_page": limit})
        response.raise_for_status()

    return [_to_summary(item) for item in response.json()["items"]]


def get_repo_labels() -> list[str]:
    """Return the names of all labels that exist in the repository."""
    with _client() as client:
        response = client.get(f"/repos/{GITHUB_REPO}/labels", params={"per_page": 100})
        response.raise_for_status()

    return [label["name"] for label in response.json()]


def list_issue_texts(limit: int = 100) -> dict[int, tuple[str, str, str]]:
    """Title, body and state of the newest issues (open and closed), in one request.

    Returns {number: (title, body, state)}. Used to compare issues with each other.
    """
    with _client() as client:
        response = client.get(
            f"/repos/{GITHUB_REPO}/issues",
            params={"state": "all", "sort": "created", "direction": "desc", "per_page": min(limit, 100)},
        )
        response.raise_for_status()

    return {
        item["number"]: (item["title"], item["body"] or "", item["state"])
        for item in response.json()
        if "pull_request" not in item
    }
