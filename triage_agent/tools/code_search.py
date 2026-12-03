"""Read-only access to the source code the agent is allowed to inspect (CODE_ROOT)."""
from pathlib import Path, PurePosixPath

from pydantic import BaseModel

from triage_agent.config import CODE_ROOT, PROJECT_ROOT

MAX_RESULTS = 30
MAX_LINES = 200
SEARCHABLE_SUFFIXES = {".py", ".js", ".ts", ".html", ".css", ".md", ".txt", ".json", ".yml", ".yaml"}


# ---------- Errors ----------

class CodeSearchError(Exception):
    """A problem the agent can understand: file not found, access denied, bad query."""


# ---------- Models ----------

class CodeMatch(BaseModel):
    path: str
    line: int
    text: str


class FileSnippet(BaseModel):
    path: str
    start_line: int
    end_line: int
    total_lines: int
    content: str


# ---------- Helpers ----------

def _code_root() -> Path:
    return (PROJECT_ROOT / CODE_ROOT).resolve()


def _relative(path: Path) -> str:
    return path.relative_to(PROJECT_ROOT).as_posix()


def normalize_path(path: str) -> str:
    """Turn the different ways a file can be written into one form: 'demo_app/reports/export.py'.

    Accepts e.g. 'demo_app/reports/export.py', 'reports/export.py',
    '/srv/app/demo_app/reports/export.py' (from a stack trace) or a Windows path with backslashes.
    """
    parts = PurePosixPath(path.strip().replace("\\", "/")).parts
    if CODE_ROOT in parts:
        parts = parts[parts.index(CODE_ROOT) + 1:]
    parts = [part for part in parts if part not in ("/", "", ".")]
    return "/".join([CODE_ROOT, *parts])


def _resolve(path: str) -> Path:
    """Map a path to a real file inside CODE_ROOT. Refuses anything outside it."""
    full_path = (PROJECT_ROOT / normalize_path(path)).resolve()
    if not full_path.is_relative_to(_code_root()):
        raise CodeSearchError(f"Access denied: '{path}' is outside {CODE_ROOT}/.")
    if not full_path.is_file():
        raise CodeSearchError(f"File not found: '{normalize_path(path)}'.")
    return full_path


def _code_files() -> list[Path]:
    return [
        path
        for path in sorted(_code_root().rglob("*"))
        if path.is_file() and path.suffix in SEARCHABLE_SUFFIXES and "__pycache__" not in path.parts
    ]


def read_lines(path: str) -> list[str]:
    """All lines of a file inside CODE_ROOT (used by the tools and by the validators)."""
    return _resolve(path).read_text(encoding="utf-8").splitlines()


# ---------- Tools ----------

def list_code_files() -> list[str]:
    """All source files the agent may read, e.g. ['demo_app/api/routes.py', ...]."""
    return [_relative(path) for path in _code_files()]


def search_code(query: str) -> list[CodeMatch]:
    """Case-insensitive text search in all source files. Returns at most MAX_RESULTS matches."""
    needle = query.strip().lower()
    if len(needle) < 2:
        raise CodeSearchError("Query is too short. Use a keyword such as a function name, route or error message.")

    matches: list[CodeMatch] = []
    for path in _code_files():
        lines = path.read_text(encoding="utf-8").splitlines()
        for number, line in enumerate(lines, start=1):
            if needle in line.lower():
                matches.append(CodeMatch(path=_relative(path), line=number, text=line.strip()))
                if len(matches) >= MAX_RESULTS:
                    return matches
    return matches


def read_file(path: str, start_line: int = 1, end_line: int | None = None) -> FileSnippet:
    """Return a range of lines from a file, each line prefixed with its number."""
    lines = read_lines(path)
    total = len(lines)
    start = max(1, start_line)
    if start > total:
        raise CodeSearchError(f"'{normalize_path(path)}' has only {total} lines.")
    end = min(total, end_line or total, start + MAX_LINES - 1)

    content = "\n".join(f"{number}: {lines[number - 1]}" for number in range(start, end + 1))
    return FileSnippet(
        path=normalize_path(path),
        start_line=start,
        end_line=end,
        total_lines=total,
        content=content,
    )
