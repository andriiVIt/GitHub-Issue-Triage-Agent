from triage_agent.tools.code_search import (
    CodeSearchError,
    list_code_files,
    normalize_path,
    read_file,
    search_code,
)

print("=== list_code_files() ===")
for path in list_code_files():
    print(" ", path)

print("\n=== search_code('session_version') ===")
for match in search_code("session_version"):
    print(f"  {match.path}:{match.line}  {match.text}")

print("\n=== read_file('demo_app/auth/session.py', 13, 23) ===")
print(read_file("demo_app/auth/session.py", 13, 23).content)

print("\n=== normalize_path: different ways to write the same file ===")
for path in [
    "demo_app/reports/export.py",
    "reports/export.py",
    "/srv/app/demo_app/reports/export.py",
    "C:\\Users\\me\\project\\demo_app\\reports\\export.py",
]:
    print(f"  {path!r:58} -> {normalize_path(path)}")

print("\n=== Things that must fail ===")
for path in ["demo_app/does_not_exist.py", "../.env", "../triage_agent/config.py"]:
    try:
        read_file(path)
        print(f"  FAIL: {path} was readable!")
    except CodeSearchError as e:
        print(f"  OK: {e}")
