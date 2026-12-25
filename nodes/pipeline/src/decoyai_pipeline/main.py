"""Analyze .eml files from the terminal.

Usage:
    decoyai-pipeline mail.eml [more.eml ...]

Standard output holds only the file names and, under each one, what the user may see
(UserOutput, as JSON). Notes and errors go to standard error, and never quote an email.

Exit code: 0 = every file was analyzed, whatever the verdicts; 1 = a file could not be
read, an email ended with an emergency result, or the program could not start;
2 = wrong usage; 130 = stopped with Ctrl+C.
"""

import asyncio
import json
import sys

from decoyai.email_parser import Limits
from phishfilter.startup import start_filter

from decoyai_pipeline.agents.placeholders import PLACEHOLDERS
from decoyai_pipeline.contracts.results import to_user_output
from decoyai_pipeline.execution.runner import run_batch
from decoyai_pipeline.graph.builder import build_graph


def main() -> int:
    try:
        return _run(sys.argv[1:])
    except KeyboardInterrupt:  # Ctrl+C, at any step: no traceback, it may quote an email
        _note("stopped")
        return 130


def _run(paths: list[str]) -> int:
    if not paths:
        _note("usage: decoyai-pipeline <file.eml> [more.eml ...]")
        return 2

    emails, unreadable = _read_files(paths)
    for number, error in unreadable.items():
        _note(f"error: {_printable(paths[number])} could not be read ({error})")
    if not emails:
        return 1

    try:
        the_filter, report = start_filter()  # ONCE, for all emails
    except Exception as error:  # for example a damaged database file
        _note(f"error: the Filter could not start ({type(error).__name__})")
        return 1
    if report.error:
        _note(f"note: the phishing-domain list was not updated ({report.error.split(':')[0]})")
    if not the_filter.available:
        _note("note: there is no usable phishing-domain list, so sender domains are not checked")

    graph = build_graph(the_filter, PLACEHOLDERS)  # ONCE, for all emails
    runs = asyncio.run(run_batch(graph, list(emails.values())))

    for number, run in zip(emails, runs, strict=True):
        print(_printable(paths[number]))
        # JSON in plain ASCII: line breaks and control characters in an explanation are
        # escaped, so it cannot imitate another result or control the terminal.
        print(json.dumps(to_user_output(run.final).model_dump(), indent=2))
    emergency = any(run.final.reason == "pipeline_error" for run in runs)
    return 1 if unreadable or emergency else 0


def _read_files(paths: list[str]) -> tuple[dict[int, bytes], dict[int, str]]:
    """({number: content}, {number: error name}), by the position of the file."""
    # One byte over the Parser's limit is enough for the Parser to refuse the file, so a
    # huge file never fills the memory.
    enough = Limits().max_input_bytes + 1
    emails, unreadable = {}, {}
    for number, path in enumerate(paths):
        try:
            with open(path, "rb") as file:  # bytes, not text
                emails[number] = file.read(enough)
        except (OSError, ValueError) as error:
            unreadable[number] = type(error).__name__
    return emails, unreadable


def _printable(name: str) -> str:
    """A file name that is safe to print in any terminal."""
    name = "".join(char if char.isprintable() else "?" for char in name)
    encoding = sys.stdout.encoding or "utf-8"
    return name.encode(encoding, "replace").decode(encoding)


def _note(text: str) -> None:
    print(text, file=sys.stderr)


if __name__ == "__main__":
    sys.exit(main())
