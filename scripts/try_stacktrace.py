"""Test the stack trace parser on the traces from issues #3 and #4 (no LLM, no network)."""
from triage_agent.tools.stacktrace import StackTraceError, parse_stack_trace

ISSUE_3 = '''When I click "Export CSV" on the reports page I get a 500 error. Server log:

```
Traceback (most recent call last):
  File "/srv/app/demo_app/api/routes.py", line 32, in get_export
    csv = build_csv(user_id, query.get("from"), query.get("to"))
  File "/srv/app/demo_app/reports/export.py", line 17, in build_csv
    lines += [format_row(order) for order in orders]
              ~~~~~~~~~~^^^^^^^
  File "/srv/app/demo_app/reports/export.py", line 7, in format_row
    unit_price = order["amount"] / order["quantity"]
                 ~~~~~~~~~~~~~~~~^~~~~~~~~~~~~~~~~~~
ZeroDivisionError: float division by zero
```'''

ISSUE_4 = '''Filtering the orders report from 01/11/2026 to 30/11/2026 gives an error. Log:

```
Traceback (most recent call last):
  File "/srv/app/demo_app/api/routes.py", line 32, in get_export
    csv = build_csv(user_id, query.get("from"), query.get("to"))
  File "/srv/app/demo_app/reports/export.py", line 14, in build_csv
    orders = filter_by_date(orders, start, end)
  File "/srv/app/demo_app/reports/filters.py", line 12, in filter_by_date
    start_date = parse_date(start)
  File "/srv/app/demo_app/reports/filters.py", line 8, in parse_date
    return datetime.strptime(value, DATE_FORMAT)
           ~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^
  File "/usr/local/lib/python3.13/_strptime.py", line 789, in _strptime_datetime
    tt, fraction, gmtoff_fraction = _strptime(data_string, format)
                                    ~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^
  File "/usr/local/lib/python3.13/_strptime.py", line 555, in _strptime
    raise ValueError("time data %r does not match format %r" %
                     (data_string, format))
ValueError: time data '01/11/2026' does not match format '%Y-%m-%d'
```'''


def show(name: str, text: str) -> None:
    print("=" * 70)
    print(name)
    trace = parse_stack_trace(text)
    print(f"Exception: {trace.exception_type}: {trace.message}")
    print(f"Raised in library code: {trace.raised_in_library}")
    print("Frames (outermost first):")
    for frame in trace.frames:
        where = frame.project_path if frame.in_project else f"{frame.file}  [LIBRARY]"
        match = "" if frame.code_matches_repo is None else f"  code matches repo: {frame.code_matches_repo}"
        print(f"  {where}:{frame.line} in {frame.function}{match}")
    deepest = trace.deepest_project_frame
    print(f"Deepest project frame: {deepest.project_path}:{deepest.line} in {deepest.function}")


show("Issue #3", ISSUE_3)
show("Issue #4", ISSUE_4)

print("=" * 70)
try:
    parse_stack_trace("The app doesn't work. Please fix.")
except StackTraceError as e:
    print("OK, no trace in issue #6 ->", e)
