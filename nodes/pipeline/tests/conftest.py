"""Shared test helpers: print every case as one table row at the end of the run.

Each test calls record(input, expected, got) BEFORE its asserts, so a failing
test still shows what really happened. At the end pytest prints:

    #   input                      expected             got                  result
    1   From: a@mail.evil.com      mail.evil.com        mail.evil.com        PASS
"""

import pytest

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
