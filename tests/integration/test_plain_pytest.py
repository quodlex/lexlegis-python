"""CM-10: plain `pytest laws/` with the plugin loaded through the `pytest11` entry point.

The package is installed in editable form in the test virtual environment, so the entry point is
real. These runs have autoload ON, as a developer's run has.
"""

import re
from importlib.metadata import entry_points
from pathlib import Path

from throwaway import law, make_project, run_pytest

PLAIN = ["-p", "no:cacheprovider"]


def test_the_entry_point_is_installed() -> None:
    found = {e.name: e.value for e in entry_points(group="pytest11")}
    # The name is the module name, so that `-p lexlegis.pytest_plugin` finds the entry point and
    # pytest does not register the module twice.
    assert found["lexlegis.pytest_plugin"] == "lexlegis.pytest_plugin"


def test_a_failing_law_fails_its_test_with_pytests_own_exit_code_and_no_records(
    tmp_path: Path,
) -> None:
    p = make_project(
        tmp_path / "p",
        {"laws/ok.py": law("OkLaw"), "laws/bad.py": law("BadLaw", ok="False", message="plain")},
    )
    r = run_pytest(p, autoload=True, report=False, plugin=False, config=PLAIN, args=("laws/",))
    assert r.code == 1, r.out + r.err
    assert "FAILED bad (check)" in r.out
    assert "1 failed, 1 passed" in r.out
    assert list(r.report_dir.iterdir()) == []
    assert not list(p.glob("*.json"))


def test_only_the_laws_directory_at_the_root_is_collected(tmp_path: Path) -> None:
    bad = law("OtherLaw", ok="False")
    p = make_project(
        tmp_path / "p",
        {
            "laws/real.py": law("RealLaw"),
            "tests/laws/other.py": bad,
            "tests/laws/test_other.py": bad,
            "src/pkg/laws/other.py": bad,
        },
    )
    r = run_pytest(
        p, autoload=True, report=False, plugin=False, config=PLAIN, args=("--collect-only", "-q")
    )
    assert re.findall(r"^\S+::\S+$", r.out, flags=re.M) == ["laws/real.py::real"], r.out
    again = run_pytest(
        p, autoload=True, report=False, plugin=False, config=PLAIN, args=("src/pkg/laws",)
    )
    assert again.code == 5, again.out


def test_the_plugin_does_not_register_twice_when_it_is_also_named_with_dash_p(
    tmp_path: Path,
) -> None:
    p = make_project(tmp_path / "p", {"laws/ok.py": law("OkLaw")})
    r = run_pytest(p, autoload=True, report=False, plugin=True, config=PLAIN, args=("laws/",))
    assert r.code == 0, r.out + r.err
    assert "1 passed" in r.out
    assert "already registered" not in r.out + r.err
