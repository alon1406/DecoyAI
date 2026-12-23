"""The import rules in nodes/pipeline/README.md, checked by reading the code."""

import ast
from pathlib import Path

import pytest

import decoyai_pipeline

ROOT = Path(decoyai_pipeline.__file__).parent
# folder -> the other folders it may import
ALLOWED = {
    "contracts": set(),
    "adapters": {"contracts"},
    "agents": {"contracts"},
    "execution": {"contracts"},
    "nodes": {"adapters", "agents", "contracts", "execution"},
    "graph": {"agents", "contracts", "nodes"},
}


def imports_of(path: Path) -> set[str]:
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, f"{path.name} uses a relative import"
            names |= {f"{node.module}.{alias.name}" for alias in node.names}
    return names


def test_every_folder_has_a_rule():
    assert {path.parent.name for path in ROOT.glob("*/*.py")} == set(ALLOWED)


@pytest.mark.parametrize("folder", ALLOWED)
def test_folder_imports_only_what_it_may(folder):
    for path in (ROOT / folder).glob("*.py"):
        names = imports_of(path)
        used = {name.split(".")[1] for name in names if name.startswith("decoyai_pipeline.")}
        assert used <= ALLOWED[folder] | {folder}, path.name
        if folder != "graph":
            assert not any(name.split(".")[0] == "langgraph" for name in names), path.name


def test_agents_see_only_contracts_not_the_parser_or_the_filter():
    for path in (ROOT / "agents").glob("*.py"):
        assert not {name.split(".")[0] for name in imports_of(path)} & {"decoyai", "phishfilter"}
