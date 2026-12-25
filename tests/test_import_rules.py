"""The import rules in src/decoyai/README.md, checked by reading the code."""

import ast
import subprocess
import sys
from graphlib import TopologicalSorter
from pathlib import Path

import pytest

import decoyai

ROOT = Path(decoyai.__file__).parent
# part of the project -> the other parts it may import
ALLOWED = {
    "parser": set(),
    "filter": set(),
    "contracts": set(),
    "agents": {"contracts"},
    "pipeline.state": {"contracts", "filter", "parser"},
    "pipeline.routing": {"pipeline.state"},
    "pipeline.safe_call": {"contracts"},
    "pipeline.runner": {"contracts", "pipeline.safe_call", "pipeline.state"},
    "pipeline.adapters": {"contracts", "filter", "parser", "pipeline.state"},
    "pipeline.nodes": {"agents", "contracts", "filter", "parser",
                       "pipeline.adapters", "pipeline.safe_call", "pipeline.state"},
    "pipeline.graph": {"agents", "filter", "pipeline.nodes", "pipeline.routing", "pipeline.state"},
    "main": {"agents", "contracts", "filter", "parser", "pipeline.graph", "pipeline.runner"},
}
# library -> the only file that may import it
ONLY_IN = {
    "langgraph": "pipeline/graph.py",
    "langsmith": "pipeline/runner.py",
    "requests": "filter/update.py",
    "sqlite3": "filter/db.py",
}
OTHER_NETWORK = {"urllib.request", "http.client", "socket", "urllib3", "httpx", "aiohttp", "ftplib", "smtplib"}
FILES = [path for path in sorted(ROOT.rglob("*.py"))
         if path.name != "__init__.py" or path.parent.name == "parser"]


def imports_of(path: Path) -> set[str]:
    """Full names, such as decoyai.pipeline.state.State. Only the Parser may use relative imports."""
    names = set()
    package = ["decoyai", *path.relative_to(ROOT).parent.parts]
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0 or part_of(path) == "parser", f"{path.name} uses a relative import"
            base = package[:len(package) - node.level + 1] if node.level else []
            names |= {".".join([*base, *([node.module] if node.module else []), alias.name])
                      for alias in node.names}
    return names


def part_of(path: Path) -> str:
    """The part a file belongs to, such as parser or pipeline.nodes."""
    first, *rest = path.relative_to(ROOT).with_suffix("").parts
    return f"pipeline.{rest[0]}" if first == "pipeline" else first


def part_of_name(name: str) -> str:
    """The same for an imported name, such as decoyai.pipeline.nodes.intake.parser_node."""
    parts = name.split(".")[1:]
    return ".".join(parts[:2]) if parts[0] == "pipeline" else parts[0]


def test_every_part_has_a_rule():
    assert {part_of(path) for path in FILES} == set(ALLOWED)
    # The __init__.py files left out of FILES hold only a description.
    for path in set(ROOT.rglob("*.py")) - set(FILES):
        assert not imports_of(path), path


@pytest.mark.parametrize("part", ALLOWED)
def test_part_imports_only_what_it_may(part):
    for path in (path for path in FILES if part_of(path) == part):
        used = {part_of_name(name) for name in imports_of(path) if name.startswith("decoyai.")}
        assert used <= ALLOWED[part] | {part}, path.name


def test_the_rules_allow_no_cycle():
    tuple(TopologicalSorter(ALLOWED).static_order())  # raises CycleError


@pytest.mark.parametrize("library", ONLY_IN)
def test_library_is_used_in_one_file_only(library):
    users = {path.relative_to(ROOT).as_posix() for path in FILES
             if any(name.split(".")[0] == library for name in imports_of(path))}
    assert users == {ONLY_IN[library]}


def test_the_matching_rules_do_not_know_how_the_list_is_stored():
    storage = {f"decoyai.filter.{name}" for name in ("db", "startup", "update")}
    for name in ("domains", "filter", "lists", "schemas", "template"):
        names = imports_of(ROOT / "filter" / f"{name}.py")
        assert not any(f"{used}.".startswith(f"{module}.") for used in names for module in storage), name


def test_no_other_network_library_is_used():
    for path in FILES:
        for name in imports_of(path):
            assert not any(f"{name}.".startswith(f"{library}.") for library in OTHER_NETWORK), path.name


@pytest.mark.parametrize("module", ["parser", "filter.startup", "contracts.inputs", "contracts.results",
                                    "agents.interfaces", "agents.placeholders"])
def test_importing_a_component_does_not_load_the_rest(module):
    """In a new process, because this one has already loaded everything."""
    code = f"import sys, decoyai.{module}; print(*sys.modules)"
    loaded = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout.split()
    part = module.split(".")[0]
    allowed = {part, *ALLOWED[part]}
    assert f"decoyai.{module}" in loaded
    assert {name.split(".")[1] for name in loaded if name.startswith("decoyai.")} <= allowed
    assert not {"langgraph", "langsmith", "langchain_core"} & set(loaded)
