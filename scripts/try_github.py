from triage_agent.tools.github import GitHubError, get_issue

# 1. An issue that exists
issue = get_issue(1)
print(issue.model_dump_json(indent=2))

# 2. An issue that does not exist: we expect our own clear error
try:
    get_issue(9999)
except GitHubError as e:
    print("Expected error:", e)