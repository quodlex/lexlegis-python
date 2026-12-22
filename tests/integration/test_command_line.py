"""CM-2: the command line, through the real command."""

from pathlib import Path

import pytest
from throwaway import law, lexlegis, make_project


def ok(tmp_path: Path) -> Path:
    return make_project(tmp_path / "p", {"laws/a.py": law("AOkLaw"), "laws/b.py": law("BOkLaw")})


@pytest.mark.parametrize(
    "args",
    [
        ["--help"], ["-h"], ["--bogus=1"], ["--json"], ["--json="], ["--law="], ["laws"],
        ["--json=a.json", "--json=b.json"], ["--law=a_ok", "--law=a_ok"], ["--law=a b"],
        ["--json", "x.json"],
    ],
)  # fmt: skip
def test_a_wrong_command_line_is_exit_2_with_a_usage_text_and_no_law_runs(
    tmp_path: Path, args: list[str]
) -> None:
    p = make_project(
        tmp_path / "p", {"laws/a.py": law("AOkLaw", top="open('ran', 'w').write('x')")}
    )
    r = lexlegis(p, *args)
    assert r.code == 2
    assert "usage: lexlegis [--json=<file>] [--law=<name>]" in r.err
    assert r.out == ""
    assert not (p / "ran").exists()
    assert r.left_over() == []


def test_a_law_name_that_no_law_has_is_exit_2_and_names_the_known_laws(tmp_path: Path) -> None:
    r = lexlegis(ok(tmp_path), "--law=nope")
    assert r.code == 2
    assert "--law=nope matches no law" in r.err
    assert "a_ok, b_ok" in r.err
    assert r.report == ""


def test_the_command_runs_from_the_current_directory(tmp_path: Path) -> None:
    a = make_project(tmp_path / "a", {"laws/x.py": law("OneLaw")})
    make_project(tmp_path / "b", {"laws/y.py": law("TwoLaw")})
    r = lexlegis(a)
    assert r.code == 0
    assert "PASSED one" in r.out
    assert "two" not in r.out


def test_no_argument_runs_every_law_in_order_of_name(tmp_path: Path) -> None:
    r = lexlegis(ok(tmp_path))
    assert r.code == 0, r.out + r.err
    assert [ln.split()[1] for ln in r.report.splitlines()] == ["a_ok", "b_ok"]


def test_the_law_option_runs_only_that_law(tmp_path: Path) -> None:
    r = lexlegis(ok(tmp_path), "--law=b_ok")
    assert r.code == 0
    assert "PASSED b_ok" in r.report
    assert "a_ok" not in r.out


def test_a_relative_json_path_is_relative_to_the_current_directory(tmp_path: Path) -> None:
    p = ok(tmp_path)
    (p / "sub").mkdir()
    r = lexlegis(p, "--json=sub/out.json")
    assert r.code == 0
    assert (p / "sub" / "out.json").is_file()


@pytest.mark.parametrize(("args", "code"), [(["--bogus=1"], 2), ([], 0)])
def test_pythoninspect_in_the_environment_does_not_change_the_exit_code(
    tmp_path: Path, args: list[str], code: int
) -> None:
    r = lexlegis(ok(tmp_path), *args, env={"PYTHONINSPECT": "1"})
    assert r.code == code


def test_python_dash_m_lexlegis_is_the_same_command() -> None:
    import subprocess
    import sys

    r = subprocess.run(
        [sys.executable, "-m", "lexlegis", "--bogus=1"], capture_output=True, text=True, check=False
    )
    assert r.returncode == 2
