from triage_agent.tools.github import (
    GitHubError,
    get_issue,
    get_repo_labels,
    list_issues,
    search_issues,
)

print("=== get_issue(1) ===")
print(get_issue(1).model_dump_json(indent=2))

print("\n=== get_issue(9999) ===")
try:
    get_issue(9999)
except GitHubError as e:
    print("Expected error:", e)

print("\n=== list_issues() ===")
for issue in list_issues(limit=5):
    print(f"#{issue.number} {issue.title} {issue.labels}")

print("\n=== search_issues('password') ===")
for issue in search_issues("password"):
    print(f"#{issue.number} {issue.title}")

print("\n=== get_repo_labels() ===")
print(get_repo_labels())