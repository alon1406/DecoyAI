"""No email leaves the computer, even when tracing is switched on in the environment.

The last tests check the same for the test run itself, which tests/conftest.py protects.

Each case runs in its own process, with the tracing variables set and a local server in
the place of the tracing service. The first test is the control: it runs the graph
directly, without run_email, and shows that this setup really does catch a leak.
"""

import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

SECRET = "planted-email-text"

SCRIPT = f'''
import asyncio, sys, tempfile
from pathlib import Path

outside = []  # every connection to another computer
def watch(event, args):
    if event == "socket.connect" and isinstance(args[1], tuple) and args[1][0] != "127.0.0.1":
        outside.append(args[1][0])
sys.addaudithook(watch)

import threading, time
from dataclasses import replace
import langsmith
from langchain_core.runnables import RunnableLambda
from langchain_core.tracers.langchain import wait_for_all_tracers
from langsmith.utils import tracing_is_enabled
from decoyai.filter.update import UpdateReport
from decoyai.filter.filter import Filter
from decoyai import main as cli
from decoyai.agents.placeholders import PLACEHOLDERS
from decoyai.pipeline.state import initial_state
from decoyai.pipeline.runner import run_batch, run_email
from decoyai.pipeline.graph import build_graph

raw = b"From: a@x.example\\r\\nSubject: {SECRET}\\r\\n\\r\\n{SECRET}"
the_filter = Filter([("evil.example", "test")], None)
graph = build_graph(the_filter, PLACEHOLDERS)
assert tracing_is_enabled()  # importing the package and building the graph change nothing

calls, late = [], []
def model(text):
    """Stands for a model call through LangChain, which is traced if tracing is on."""
    calls.append(RunnableLambda(lambda given: given).invoke(text))

async def linguistic(given):
    """An agent that calls the model in its own task and in every kind of thread."""
    model(given.body)
    await asyncio.to_thread(model, given.body)
    await asyncio.get_running_loop().run_in_executor(None, model, given.body)
    thread = threading.Thread(target=model, args=(given.body,))
    thread.start()
    while thread.is_alive():
        await asyncio.sleep(0.01)
    def after_the_run():
        time.sleep(0.3)
        model(given.body)
    late.append(threading.Thread(target=after_the_run))
    late[-1].start()
    return await PLACEHOLDERS.linguistic(given)

threads = replace(PLACEHOLDERS, linguistic=linguistic)
threads_graph = build_graph(the_filter, threads)

case = sys.argv[1]
if case == "graph alone":
    asyncio.run(graph.ainvoke(initial_state("run-1", raw)))
elif case == "threads with the context only":
    async def context_only():
        with langsmith.tracing_context(enabled=False):
            await threads_graph.ainvoke(initial_state("run-1", raw))
    asyncio.run(context_only())
elif case == "run_email, threads":
    asyncio.run(run_email(threads_graph, raw))
elif case == "run_batch, threads":
    asyncio.run(run_batch(threads_graph, [raw] * 5))
elif case == "switched on by code":
    langsmith.configure(enabled=True)
    with langsmith.tracing_context(enabled=True):
        asyncio.run(run_batch(threads_graph, [raw] * 2))
elif case == "run_email":
    asyncio.run(run_email(graph, raw))
elif case == "run_batch":
    runs = asyncio.run(run_batch(graph, [raw, "not bytes", raw, raw, raw, raw]))
    assert [run.final.reason == "pipeline_error" for run in runs] == [False, True] + [False] * 4
elif case == "obsolete variable":
    runs = asyncio.run(run_batch(graph, [raw, raw]))
    assert [run.final.reason for run in runs] == ["pipeline_error"] * 2
elif case in ("command", "command, threads"):
    if case == "command, threads":
        cli.PLACEHOLDERS = threads
    with tempfile.TemporaryDirectory() as folder:
        files = [Path(folder) / f"{{n}}.eml" for n in range(4)]
        for file in files:
            file.write_bytes(raw)
        cli.start_filter = lambda: (the_filter, UpdateReport(False, None))
        sys.argv = ["decoyai-pipeline", *map(str, files)]
        assert cli.main() == 0
for thread in late:
    thread.join()
if "threads" in case or late:
    emails = {{"run_batch, threads": 5, "command, threads": 4, "switched on by code": 2}}.get(case, 1)
    assert len(calls) == 5 * emails, len(calls)  # every model call really happened
wait_for_all_tracers()
assert not outside, outside
'''


@pytest.fixture
def service():
    """A local stand-in for the tracing service. Returns (its address, what it received)."""
    received = []

    class Handler(BaseHTTPRequestHandler):
        def answer(self):
            if "chunked" in self.headers.get("Transfer-Encoding", ""):
                body = b""
                while size := int(self.rfile.readline(), 16):
                    body += self.rfile.read(size)
                    self.rfile.readline()
            else:
                body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            received.append(body)
            self.send_response(200)
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"{}")
        do_GET = do_POST = do_PATCH = answer

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}", received
    server.shutdown()
    server.server_close()


def tracing_on(address: str) -> dict[str, str]:
    """The environment of a computer that sends its traces to this address."""
    return os.environ | {
        "LANGSMITH_TRACING": "true", "LANGSMITH_TRACING_V2": "true",
        "LANGCHAIN_TRACING_V2": "true",
        "LANGSMITH_ENDPOINT": address, "LANGCHAIN_ENDPOINT": address,
        "LANGSMITH_API_KEY": "not-a-real-key",
        "LANGSMITH_DISABLE_RUN_COMPRESSION": "true",  # so the control can read the text
    }


def run_case(case: str, address: str, **more: str) -> str:
    """Run one case with tracing switched on. Returns everything it printed."""
    done = subprocess.run([sys.executable, "-c", SCRIPT, case], env=tracing_on(address) | more,
                          timeout=60, capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr[-2000:]
    return done.stdout + done.stderr


def test_control_the_graph_alone_would_send_the_email(service):
    address, received = service
    run_case("graph alone", address)
    assert SECRET.encode() in b"".join(received)


def test_control_the_setting_of_one_run_does_not_reach_the_threads_of_an_agent(service):
    """Why run_email also switches tracing off for the whole process."""
    address, received = service
    run_case("threads with the context only", address)
    assert SECRET.encode() in b"".join(received)


@pytest.mark.parametrize("case", [
    "run_email", "run_batch", "command",
    "run_email, threads", "run_batch, threads", "command, threads", "switched on by code"])
def test_nothing_is_sent_and_nothing_is_printed(service, case):
    address, received = service
    printed = run_case(case, address)
    assert received == []
    assert SECRET not in printed


@pytest.mark.parametrize("name", ["LANGCHAIN_TRACING", "LANGCHAIN_HANDLER"])
def test_obsolete_variable_stops_the_analysis_but_sends_nothing(service, name):
    """LangChain refuses to run with these when tracing is off. The runner still answers."""
    address, received = service
    printed = run_case("obsolete variable", address, **{name: "true"})
    assert received == []
    assert SECRET not in printed


# ---------- the test run itself ----------

ROOT = Path(__file__).parents[2]
# An ordinary test that calls the graph directly, and the sender of its made-up email.
GRAPH_TEST = ("tests/integration/test_graph.py"
              "::test_every_placeholder_is_listed_when_nothing_is_implemented")
SENDER = b"friend@gmail.com"
NO_VARIABLES_TEST = ("tests/integration/test_privacy.py"
                     "::test_processes_started_by_a_test_do_not_inherit_tracing")
RUN_PYTEST = """
import sys

outside = []  # every attempt to reach another computer. It is also stopped
def watch(event, args):
    if event == "socket.getaddrinfo":
        host = args[0]
    elif event == "socket.connect" and isinstance(args[1], tuple):
        host = args[1][0]
    else:
        return
    if host not in ("127.0.0.1", "localhost"):
        outside.append(host)
        raise OSError("no outside connections in this test")
sys.addaudithook(watch)

import pytest
from langchain_core.tracers.langchain import wait_for_all_tracers
from langsmith.utils import tracing_is_enabled
assert tracing_is_enabled()  # it is really on, and something has read it before the tests
code = pytest.main(sys.argv[1:])
wait_for_all_tracers()
assert not outside, outside
sys.exit(code)
"""


def run_tests(address: str, *arguments: str, **more: str) -> str:
    """Run a pytest of its own, on a computer with tracing switched on."""
    done = subprocess.run([sys.executable, "-c", RUN_PYTEST, "-q", *arguments],
                          cwd=ROOT, env=tracing_on(address) | more, timeout=60,
                          capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, (done.stdout + done.stderr)[-2000:]
    return done.stdout


def test_control_an_unprotected_test_run_would_send_its_emails(service):
    """The same test without conftest.py. It shows that the next test can catch a leak."""
    address, received = service
    assert "1 passed" in run_tests(address, "--noconftest", GRAPH_TEST)
    assert SENDER in b"".join(received)


@pytest.mark.parametrize("more", [{}, {"LANGCHAIN_TRACING": "true"}, {"LANGCHAIN_HANDLER": "x"}],
                         ids=["current variables", "obsolete variable", "obsolete handler"])
def test_a_test_run_sends_nothing(service, more):
    address, received = service
    assert "2 passed" in run_tests(address, GRAPH_TEST, NO_VARIABLES_TEST, **more)
    assert received == []


def test_processes_started_by_a_test_do_not_inherit_tracing():
    """Also run above, on a computer where the variables are set."""
    assert [name for name in os.environ if name.startswith(("LANGSMITH_", "LANGCHAIN_"))] == []
