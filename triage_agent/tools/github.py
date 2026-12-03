import httpx
from pydantic import BaseModel

from triage_agent.config import GITHUB_REPO, GITHUB_TOKEN

API_URL = "https://api.github.com"


class GitHubError(Exception):
    """Our own error type, so the agent can tell GitHub problems apart from bugs in our code."""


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