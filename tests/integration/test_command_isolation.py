"""CM-3 and the project settings: no setting of the project or environment changes which laws run.

Each variant must give the exit code and the JSON file of the same project without the setting.
"""

import json
import os
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest
from throwaway import Cmd, law, lexlegis, make_project

TRAP = "raise RuntimeError('a file outside laws/ was imported')\n"
RESEED = """
import random
def pytest_runtest_setup(item):
    random.seed(0)
def pytest_runtest_call(item):
    random.seed(0)
"""
HOSTILE_CONFTEST = """
def pytest_configure(config):
    config.option.keyword = 'nomatch'
    config.option.maxfail = 1
"""
BASE: dict[str, str] = {
    "laws/a_ok.py": law("AOkLaw"),
    "laws/sub/b_bad.py": law("BBadLaw", ok="False", message="bad"),
    "laws/c_ok.py": law("COkLaw"),
    "test_trap.py": TRAP,
    "trap.py": TRAP,
    "other/test_other.py": TRAP,
}
SEED = {"LEXLEGIS_SEED": "12345"}


def run(tmp_path: Path, files: Mapping[str, str], env: Mapping[str, str] | None = None) -> Cmd:
    p = make_project(tmp_path / "p", {**BASE, **files})
    return lexlegis(p, "--json=out.json", env={**SEED, **(env or {})})


def baseline(tmp_path: Path) -> Any:
    b = run(tmp_path / "base", {})
    assert b.code == 1, b.out + b.err
    doc = b.json()
    assert [x["name"] for x in doc["laws"]] == ["a_ok", "b_bad", "c_ok"]
    return doc


CONFIGS = {
    "pytest.ini": "[pytest]\naddopts = -x -k nomatch -p no:lexlegis\ntestpaths = other\n",
    "tox.ini": "[pytest]\naddopts = -x -k nomatch\npython_files = *.py\nnorecursedirs = laws\n",
    "setup.cfg": "[tool:pytest]\naddopts = --maxfail=1 -k nomatch\npython_files = *.py\n",
    "pyproject.toml": (
        "[tool.pytest.ini_options]\naddopts = '-x -k nomatch -p no:cacheprovider'\n"
        "testpaths = ['other']\npython_files = ['*.py']\nnorecursedirs = ['laws']\n"
        "required_plugins = 'nonexistent-plugin'\nminversion = '99'\n"
    ),
    "pytest.ini ": "[pytest]\nnorecursedirs = laws sub\npython_files = *.py\n",
}


@pytest.mark.parametrize("name", sorted(CONFIGS))
def test_a_pytest_configuration_file_changes_nothing(tmp_path: Path, name: str) -> None:
    want = baseline(tmp_path)
    r = run(tmp_path / "v", {name.strip(): CONFIGS[name]})
    assert r.code == 1, r.out + r.err
    assert r.json() == want


def test_a_conftest_that_only_adds_a_fixture_or_reseeds_random_changes_nothing(
    tmp_path: Path,
) -> None:
    want = baseline(tmp_path)
    r = run(
        tmp_path / "v",
        {"conftest.py": RESEED + "import pytest\n@pytest.fixture(autouse=True)\ndef f(): yield\n"},
    )
    assert r.code == 1, r.out + r.err
    assert r.json() == want


def test_a_conftest_in_laws_that_reseeds_random_changes_nothing(tmp_path: Path) -> None:
    want = baseline(tmp_path)
    r = run(tmp_path / "v", {"laws/conftest.py": RESEED})
    assert r.code == 1, r.out + r.err
    assert r.json() == want


def test_a_conftest_that_deselects_every_law_gives_exit_2_never_exit_0(tmp_path: Path) -> None:
    r = run(tmp_path, {"conftest.py": HOSTILE_CONFTEST})
    assert r.code == 2
    assert not (tmp_path / "p" / "out.json").exists()
    assert "never started" in r.err


@pytest.mark.parametrize(
    "env",
    [
        {"PYTEST_ADDOPTS": "-x -k nomatch"},
        {"PYTEST_ADDOPTS": "--maxfail=1 -p no:lexlegis -o python_files=*.py"},
        {"PYTEST_PLUGINS": "nonexistent"},
        {"PYTEST_PLUGINS": "reseed"},
        {"PYTHONOPTIMIZE": "2"},
        {"PYTHONOPTIMIZE": "1"},
        {"LEXLEGIS_LAW": "zzz"},
        {"LEXLEGIS_REPORT_DIR": "/nonexistent"},
        {"PYTEST_DISABLE_PLUGIN_AUTOLOAD": ""},
    ],
)
def test_an_environment_variable_of_pytest_changes_nothing(
    tmp_path: Path, env: dict[str, str]
) -> None:
    want = baseline(tmp_path)
    r = run(tmp_path / "v", {"reseed.py": RESEED}, env)
    assert r.code == 1, r.out + r.err
    assert r.json() == want


def test_the_laws_see_the_environment_and_the_streams_that_the_prd_promises(
    tmp_path: Path,
) -> None:
    probe = """
import json, os, sys
snapshot = {
    "optimize": sys.flags.optimize,
    "autoload": os.environ.get("PYTEST_DISABLE_PLUGIN_AUTOLOAD"),
    "addopts": "PYTEST_ADDOPTS" in os.environ,
    "plugins": "PYTEST_PLUGINS" in os.environ,
    "seed": os.environ.get("LEXLEGIS_SEED"),
    "cwd": os.getcwd(),
    "exe": sys.executable,
    "stdin": os.readlink("/proc/self/fd/0"),
    "argv": sys.orig_argv,
}
open("probe.json", "w").write(json.dumps(snapshot))
"""
    p = make_project(tmp_path / "p", {"laws/a.py": law("AOkLaw", top=probe)})
    env = {**SEED, "PYTEST_ADDOPTS": "-x", "PYTEST_PLUGINS": "nope", "PYTHONOPTIMIZE": "2"}
    r = lexlegis(p, env=env)
    assert r.code == 0, r.out + r.err
    s = json.loads((p / "probe.json").read_text())
    assert s["optimize"] == 0
    assert s["autoload"] == "1"
    assert (s["addopts"], s["plugins"]) == (False, False)
    assert s["seed"] == "12345"
    assert os.path.realpath(s["cwd"]) == os.path.realpath(p)
    assert s["exe"] == sys.executable
    assert s["stdin"] == "/dev/null"
    argv = s["argv"]
    assert argv[1:3] == ["-m", "pytest"]
    assert "-O" not in argv
    assert argv[-1] == "laws"
    assert argv[argv.index("-o") + 1].startswith("python_files=")
    assert "norecursedirs=" in argv
    assert "addopts=" in argv
    assert "lexlegis.pytest_plugin" in argv
    assert "no:cacheprovider" in argv


def test_the_command_leaves_nothing_in_the_temporary_directory(tmp_path: Path) -> None:
    r = run(tmp_path, {})
    assert r.left_over() == []
    assert not os.path.exists(tmp_path / "p" / ".pytest_cache")
