"""HR-5: the built sdist and wheel work in a clean environment.

`scripts/check-package.sh` builds the files, then runs this suite on each Python version with
LEXLEGIS_DIST set to the folder that holds them. Without it, the suite is skipped.
"""

import json
import os
import shutil
import subprocess
import sys
import tarfile
import zipfile
from email import message_from_string
from pathlib import Path

import pytest

DIST = os.environ.get("LEXLEGIS_DIST")
pytestmark = pytest.mark.skipif(DIST is None, reason="LEXLEGIS_DIST is not set")

SAMPLE = Path(__file__).parent / "sample"
SEED = "1"


def one(pattern: str) -> Path:
    assert DIST is not None
    found = list(Path(DIST).glob(pattern))
    assert len(found) == 1, found
    return found[0]


@pytest.fixture(scope="module")
def wheel_names() -> list[str]:
    with zipfile.ZipFile(one("lexlegis-*.whl")) as z:
        return z.namelist()


def test_the_wheel_holds_the_package_and_py_typed_and_no_tests(wheel_names: list[str]) -> None:
    assert "lexlegis/py.typed" in wheel_names
    assert "lexlegis/__init__.py" in wheel_names
    tops = {n.split("/")[0] for n in wheel_names}
    assert tops == {"lexlegis", "lexlegis-0.1.1.dist-info"}, tops
    assert not [n for n in wheel_names if "test" in n.split("/")[0:-1] or "__pycache__" in n]


def test_the_wheel_declares_the_command_the_plugin_and_only_pytest() -> None:
    with zipfile.ZipFile(one("lexlegis-*.whl")) as z:
        meta = message_from_string(z.read("lexlegis-0.1.1.dist-info/METADATA").decode())
        entry = z.read("lexlegis-0.1.1.dist-info/entry_points.txt").decode()
    runtime = [r for r in meta.get_all("Requires-Dist") or [] if "extra ==" not in r]
    assert runtime == ["pytest<10,>=9"]
    assert meta["Requires-Python"] == ">=3.11"
    assert "lexlegis = lexlegis.cli.main:main" in entry
    assert "lexlegis.pytest_plugin = lexlegis.pytest_plugin" in entry
    assert "Typing :: Typed" in (meta.get_all("Classifier") or [])
    assert "Framework :: Pytest" in (meta.get_all("Classifier") or [])


def test_the_sdist_ships_only_what_belongs() -> None:
    with tarfile.open(one("lexlegis-*.tar.gz")) as t:
        names = [n.split("/", 1)[1] for n in t.getnames() if "/" in n]
    assert "pyproject.toml" in names
    assert "PKG-INFO" in names
    assert "src/lexlegis/py.typed" in names
    assert "tests/packaging/sample/laws/failing.py" in names
    # The shipped tests read these.
    assert {"doc/guide/reset.md", "scripts/py.sh", ".github/workflows/ci.yml"} <= set(names)
    bad = [
        n
        for n in names
        if any(p in n.split("/") for p in (".venv", ".hypothesis", "__pycache__", ".git"))
        or n.endswith((".pyc", ".bak"))
    ]
    assert bad == []
    tops = {n.split("/")[0] for n in names}
    assert tops <= {
        ".gitignore",
        ".github",
        "PKG-INFO",
        "doc",
        "scripts",
        "pyproject.toml",
        "src",
        "tests",
        "README.md",
        "CHANGELOG.md",
        "LICENSE",
    }, tops


@pytest.fixture(scope="module")
def venv(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A clean venv with only the wheel (and what pip pulls in for it)."""
    root = tmp_path_factory.mktemp("clean") / "venv"
    subprocess.run([sys.executable, "-m", "venv", str(root)], check=True)
    subprocess.run(
        [str(root / "bin" / "pip"), "install", "--quiet", str(one("lexlegis-*.whl"))], check=True
    )
    return root


def run(venv: Path, cwd: Path, *argv: str, seed: bool = False) -> subprocess.CompletedProcess[str]:
    env = {"PATH": f"{venv / 'bin'}:/usr/bin:/bin", "HOME": str(cwd), "LANG": "C.UTF-8"}
    if seed:
        env["LEXLEGIS_SEED"] = SEED
    return subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True, timeout=300)


def project(tmp_path: Path, *drop: str) -> Path:
    p = tmp_path / "p"
    shutil.copytree(SAMPLE / "laws", p / "laws", ignore=shutil.ignore_patterns("__pycache__"))
    for name in drop:
        (p / "laws" / f"{name}.py").unlink()
    return p


def test_only_pytest_and_its_own_dependencies_are_installed(venv: Path, tmp_path: Path) -> None:
    code = (
        "from importlib.metadata import distributions, requires\n"
        "from packaging.requirements import Requirement\n"
        "need, todo = set(), ['pytest']\n"
        "while todo:\n"
        "    n = todo.pop().lower().replace('_', '-')\n"
        "    if n in need: continue\n"
        "    need.add(n)\n"
        "    for r in requires(n) or []:\n"
        "        q = Requirement(r)\n"
        "        if q.marker is None or q.marker.evaluate({'extra': ''}): todo.append(q.name)\n"
        "have = {d.metadata['Name'].lower().replace('_', '-') for d in distributions()}\n"
        "extra = have - need - {'lexlegis', 'pip', 'setuptools'}\n"
        "print(sorted(extra))\n"
    )
    r = run(venv, tmp_path, str(venv / "bin" / "python"), "-I", "-c", code)
    assert (r.returncode, r.stdout.strip()) == (0, "[]"), r.stderr


def test_a_passing_law_gives_exit_0(venv: Path, tmp_path: Path) -> None:
    r = run(venv, project(tmp_path, "failing", "broken"), "lexlegis")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "PASSED passing" in r.stdout


def test_a_failing_law_gives_exit_1_and_the_expected_json(venv: Path, tmp_path: Path) -> None:
    p = project(tmp_path, "broken")
    r = run(venv, p, "lexlegis", "--json=out.json", seed=True)
    assert r.returncode == 1, r.stdout + r.stderr
    got = json.loads((p / "out.json").read_text())
    assert got == json.loads((SAMPLE / "expected.json").read_text())


def test_a_broken_law_gives_exit_2_and_no_json(venv: Path, tmp_path: Path) -> None:
    p = project(tmp_path)
    r = run(venv, p, "lexlegis", "--json=out.json")
    assert r.returncode == 2, r.stdout + r.stderr
    assert not (p / "out.json").exists()


def test_plain_pytest_loads_the_plugin_by_itself(venv: Path, tmp_path: Path) -> None:
    p = project(tmp_path, "broken")
    py = str(venv / "bin" / "pytest")
    r = run(venv, p, py, "laws/", "-p", "no:cacheprovider")
    assert r.returncode == 1, r.stdout + r.stderr
    assert "1 failed, 1 passed" in r.stdout
    # Control: with the plugin off, the same folder collects nothing.
    off = run(venv, p, py, "laws/", "-p", "no:cacheprovider", "-p", "no:lexlegis.pytest_plugin")
    assert off.returncode == 5, off.stdout + off.stderr
