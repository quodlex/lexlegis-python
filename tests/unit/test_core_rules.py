"""The core rules of doc/rules/architecture.md, checked on the source."""

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "src" / "lexlegis"
CORE = sorted(
    p
    for p in SRC.rglob("*.py")
    if p.name != "pytest_plugin.py" and "cli" not in p.relative_to(SRC).parts
)


@pytest.mark.parametrize("path", CORE, ids=lambda p: p.name)
def test_the_core_follows_the_rules(path: Path) -> None:
    tree = ast.parse(path.read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            assert not any(a.name.split(".")[0] in ("random", "pytest") for a in node.names)
        if isinstance(node, ast.ImportFrom):
            assert (node.module or "").split(".")[0] not in ("random", "pytest")
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            assert node.func.id not in ("hash", "id", "set", "frozenset")
        assert not isinstance(node, (ast.Set, ast.SetComp))


def test_there_is_a_core_to_check() -> None:
    assert {"engine.py", "shrink.py", "draw.py", "execute.py"} <= {p.name for p in CORE}
