"""Deterministic parser for Python stack traces (no LLM).

Turns a traceback into frames and marks which frames belong to our project (CODE_ROOT)
and which belong to libraries or the Python standard library.
"""
import re
from pathlib import PurePosixPath

from pydantic import BaseModel

from triage_agent.config import CODE_ROOT
from triage_agent.tools import code_search

TRACEBACK_START = "Traceback (most recent call last):"
FRAME_LINE = re.compile(r'^\s*File "(?P<file>[^"]+)", line (?P<line>\d+), in (?P<function>.+?)\s*$')
CARET_LINE = re.compile(r"^\s*[~^]+[~^\s]*$")  # the ~~~^^^ markers Python 3.11+ prints under code
EXCEPTION_LINE = re.compile(r"^(?P<type>[A-Za-z_][\w.]*(?:Error|Exception|Exit|Interrupt|Warning|\w*))(?::\s?(?P<message>.*))?$")


# ---------- Models ----------

class Frame(BaseModel):
    file: str                       # path exactly as written in the trace
    line: int
    function: str
    code: str | None                # the source line Python printed under the frame
    in_project: bool                # True if the file is part of our code (CODE_ROOT)
    project_path: str | None        # e.g. "demo_app/reports/export.py" when in_project
    code_matches_repo: bool | None  # does the code in the trace match the repo at that line?


class StackTrace(BaseModel):
    exception_type: str
    message: str
    frames: list[Frame]                     # outermost call first, as Python prints them
    project_frames: list[Frame]
    deepest_project_frame: Frame | None     # the last place where our own code was running
    raised_in_library: bool                 # True if the error was raised outside our code


class StackTraceError(Exception):
    """The text does not contain a Python stack trace that can be parsed."""


# ---------- Helpers ----------

def _project_info(file: str, line: int, code: str | None) -> tuple[bool, str | None, bool | None]:
    """Is this file part of our project? If yes, return its normalized path and check the code line."""
    parts = PurePosixPath(file.replace("\\", "/")).parts
    if CODE_ROOT not in parts:
        return False, None, None
    try:
        lines = code_search.read_lines(file)
    except code_search.CodeSearchError:
        return False, None, None

    project_path = code_search.normalize_path(file)
    if code is None or not 1 <= line <= len(lines):
        return True, project_path, None
    return True, project_path, " ".join(lines[line - 1].split()) == " ".join(code.split())


# ---------- Public function ----------

def parse_stack_trace(text: str) -> StackTrace:
    """Parse the LAST Python traceback found in the text (e.g. an issue body)."""
    start = text.rfind(TRACEBACK_START)
    if start == -1:
        raise StackTraceError("No Python stack trace ('Traceback (most recent call last):') found.")

    lines = text[start:].splitlines()[1:]
    raw_frames: list[dict] = []
    exception_type, message = None, ""

    for line in lines:
        frame_match = FRAME_LINE.match(line)
        if frame_match:
            raw_frames.append({**frame_match.groupdict(), "code": None})
            continue
        if not line.strip() or CARET_LINE.match(line) or line.strip().startswith("```"):
            continue
        if line.startswith((" ", "\t")):
            # Indented line after a frame = the source code of that frame (first line only)
            if raw_frames and raw_frames[-1]["code"] is None:
                raw_frames[-1]["code"] = line.strip()
            continue
        # First non-indented line after the frames = the exception
        exception_match = EXCEPTION_LINE.match(line.strip())
        if exception_match and raw_frames:
            exception_type = exception_match.group("type")
            message = (exception_match.group("message") or "").strip()
            break

    if not raw_frames or exception_type is None:
        raise StackTraceError("Found 'Traceback' but could not read its frames and exception line.")

    frames = []
    for raw in raw_frames:
        line_number = int(raw["line"])
        in_project, project_path, matches = _project_info(raw["file"], line_number, raw["code"])
        frames.append(
            Frame(
                file=raw["file"],
                line=line_number,
                function=raw["function"],
                code=raw["code"],
                in_project=in_project,
                project_path=project_path,
                code_matches_repo=matches,
            )
        )

    project_frames = [frame for frame in frames if frame.in_project]
    return StackTrace(
        exception_type=exception_type,
        message=message,
        frames=frames,
        project_frames=project_frames,
        deepest_project_frame=project_frames[-1] if project_frames else None,
        raised_in_library=not frames[-1].in_project,
    )
