"""No email leaves the computer, even when tracing is switched on in the environment.

Each case runs in its own process, with the tracing variables set and a local server in
the place of the tracing service. The first test is the control: it runs the graph
directly, without run_email, and shows that this setup really does catch a leak.
"""

import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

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

from langchain_core.tracers.langchain import wait_for_all_tracers
from offline.update import UpdateReport
from phishfilter.filter import Filter
from decoyai_pipeline import main as cli
from decoyai_pipeline.agents.placeholders import PLACEHOLDERS
from decoyai_pipeline.contracts.state import initial_state
from decoyai_pipeline.execution.runner import run_batch, run_email
from decoyai_pipeline.graph.builder import build_graph

raw = b"From: a@x.example\\r\\nSubject: {SECRET}\\r\\n\\r\\n{SECRET}"
the_filter = Filter([("evil.example", "test")], None)
graph = build_graph(the_filter, PLACEHOLDERS)
case = sys.argv[1]
if case == "graph alone":
    asyncio.run(graph.ainvoke(initial_state("run-1", raw)))
elif case == "run_email":
    asyncio.run(run_email(graph, raw))
elif case == "run_batch":
    runs = asyncio.run(run_batch(graph, [raw, "not bytes", raw, raw, raw, raw]))
    assert [run.final.reason == "pipeline_error" for run in runs] == [False, True] + [False] * 4
elif case == "obsolete variable":
    runs = asyncio.run(run_batch(graph, [raw, raw]))
    assert [run.final.reason for run in runs] == ["pipeline_error"] * 2
elif case == "command":
    with tempfile.TemporaryDirectory() as folder:
        files = [Path(folder) / f"{{n}}.eml" for n in range(4)]
        for file in files:
            file.write_bytes(raw)
        cli.start_filter = lambda: (the_filter, UpdateReport(False, None))
        sys.argv = ["decoyai-pipeline", *map(str, files)]
        assert cli.main() == 0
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


def run_case(case: str, address: str, **more: str) -> str:
    """Run one case with tracing switched on. Returns everything it printed."""
    environment = os.environ | {
        "LANGSMITH_TRACING": "true", "LANGSMITH_TRACING_V2": "true",
        "LANGCHAIN_TRACING_V2": "true",
        "LANGSMITH_ENDPOINT": address, "LANGCHAIN_ENDPOINT": address,
        "LANGSMITH_API_KEY": "not-a-real-key",
        "LANGSMITH_DISABLE_RUN_COMPRESSION": "true",  # so the control can read the text
    } | more
    done = subprocess.run([sys.executable, "-c", SCRIPT, case], env=environment, timeout=60,
                          capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr[-2000:]
    return done.stdout + done.stderr


def test_control_the_graph_alone_would_send_the_email(service):
    address, received = service
    run_case("graph alone", address)
    assert SECRET.encode() in b"".join(received)


@pytest.mark.parametrize("case", ["run_email", "run_batch", "command"])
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
