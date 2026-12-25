"""Shared by all tests: switches outside tracing off, and prints a table of the cases.

Tracing: some tests call the graph directly, without the protection of run_email. If this
computer has LangSmith tracing switched on, their made-up emails would be sent to the
service. So it is switched off here, before pytest loads any test. A test that needs
tracing switches it on by itself, with a local server (integration/test_privacy.py).

Each test calls record(input, expected, got) BEFORE its asserts, so a failing
test still shows what really happened. At the end pytest prints:

    #   input                      expected             got                  result
    1   From: a@mail.evil.com      mail.evil.com        mail.evil.com        PASS
"""

import os

import langsmith
import pytest

# The variables, also for every process that a test starts. All of them, because the
# obsolete ones make LangChain refuse to run, and the others hold addresses and keys.
for name in list(os.environ):
    if name.upper().startswith(("LANGSMITH_", "LANGCHAIN_")):
        del os.environ[name]
# This process, also if something has already read the variables.
langsmith.configure(enabled=False)

ROWS: list[tuple[str, str, str, str]] = []  # (test id, input, expected, got)


@pytest.fixture
def record(request):
    """Call record(input, expected, got) inside a test to add one table row."""
    def add_row(given: str, expected: str, got: str) -> None:
        ROWS.append((request.node.nodeid, given, expected, got))
    return add_row


def pytest_terminal_summary(terminalreporter):
    if not ROWS:
        return
    result = {}
    for key, word in (("passed", "PASS"), ("failed", "FAIL"), ("error", "FAIL")):
        for report in terminalreporter.stats.get(key, []):
            result[report.nodeid] = word

    width_in = min(48, max(len("input"), *(len(r[1]) for r in ROWS)))
    width_exp = max(len("expected"), *(len(r[2]) for r in ROWS))
    width_got = max(len("got"), *(len(r[3]) for r in ROWS))

    write = terminalreporter.write_line
    terminalreporter.write_sep("=", "input / expected / got")
    write(f"{'#':3} {'input':{width_in}}  {'expected':{width_exp}}  {'got':{width_got}}  result")
    for number, (test_id, given, expected, got) in enumerate(ROWS, start=1):
        word = result.get(test_id, "?")
        mark = "" if word == "PASS" else "   <-- check"
        write(f"{number:<3} {given[:width_in]:{width_in}}  {expected:{width_exp}}  "
              f"{got:{width_got}}  {word}{mark}")
