"""CM-2, CM-3, CM-6 to CM-9: `run_command` with fakes for the process, the clock and the files."""

import json
from pathlib import Path

import pytest
from memfs import DIR, FakeChild, Out, World

from lexlegis.cli.command import run_command
from lexlegis.encode import json_text
from lexlegis.render import law_json
from lexlegis.report import Report
from lexlegis.reportdir import make_record

CWD = Path("/proj")
PASS = Report("a", "passed", 1, 5)
FAIL = Report("b", "failed", 2, 7, "check", "bad", [])


def put(
    w: World, name: str, state: str, report: Report | None = None, cause: str | None = None
) -> None:
    rec = make_record(state, name, f"/proj/laws/{name}.py", report=report, cause=cause)
    w.files[DIR / f"{name}.json"] = json_text(rec).encode()


def run(w: World, argv: list[str], env: dict[str, str] | None = None) -> tuple[int, Out, Out]:
    out, err = Out(), Out()
    code = run_command(argv, env or {}, out, err, CWD, w.system())
    return code, out, err


def passing(w: World) -> None:
    w.on_start = lambda env: put(w, "a", "passed", PASS)


# --- CM-2 ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "argv", [["--help"], ["--json="], ["x"], ["--law=a b"], ["--json=a", "--json=b"]]
)
def test_a_wrong_command_line_is_exit_2_with_the_usage_and_no_child(argv: list[str]) -> None:
    w = World()
    code, out, err = run(w, argv)
    assert code == 2
    assert "usage: lexlegis" in err.text
    assert out.text == ""
    assert w.started == []


def test_no_laws_directory_is_exit_2_and_no_child() -> None:
    w = World()
    w.dirs.discard(Path("/proj/laws"))
    code, _, err = run(w, [])
    assert code == 2
    assert "laws" in err.text
    assert w.started == []
    assert w.removed_dirs == []


# --- CM-3 ---------------------------------------------------------------------------------------


def test_the_child_command_line_is_the_one_of_the_prd() -> None:
    w = World()
    passing(w)
    ini: list[bytes] = []
    w.on_start = lambda env: ini.append(w.files[DIR / "empty.ini"])
    run(w, [])
    ((args, _, cwd),) = w.started
    assert cwd == CWD
    assert args == [
        "/usr/bin/python3", "-m", "pytest",
        "-c", str(DIR / "empty.ini"), f"--rootdir={CWD}",
        "-p", "no:cacheprovider",
        "-o", "python_files=lexlegis_no_file_has_this_name",
        "-o", "norecursedirs=",
        "-o", "addopts=",
        "-p", "lexlegis.pytest_plugin",
        "laws",
    ]  # fmt: skip
    assert "-O" not in args
    assert ini == [b""]


def test_the_child_environment_is_cleaned_and_the_internal_values_are_set() -> None:
    w = World()
    passing(w)
    env = {
        "PATH": "/bin", "PYTEST_ADDOPTS": "-x", "PYTEST_PLUGINS": "nope", "PYTHONOPTIMIZE": "2",
        "LEXLEGIS_REPORT_DIR": "/elsewhere", "LEXLEGIS_LAW": "other", "LEXLEGIS_SEED": "42",
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "",
    }  # fmt: skip
    run(w, [], env)
    ((_, child_env, _),) = w.started
    assert child_env == {
        "PATH": "/bin", "LEXLEGIS_SEED": "42", "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "LEXLEGIS_REPORT_DIR": str(DIR),
    }  # fmt: skip


def test_the_law_option_goes_to_the_child_in_the_environment() -> None:
    w = World()
    w.on_start = lambda env: put(w, "a", "passed", PASS)
    run(w, ["--law=a"], {"LEXLEGIS_LAW": "other"})
    assert w.started[0][1]["LEXLEGIS_LAW"] == "a"


def test_the_environment_of_the_caller_is_not_changed() -> None:
    w = World()
    passing(w)
    env = {"PYTEST_ADDOPTS": "-x"}
    run(w, [], env)
    assert env == {"PYTEST_ADDOPTS": "-x"}


def test_a_child_that_cannot_start_is_exit_2_and_the_directory_is_removed() -> None:
    w = World()
    w.refuse_start = OSError(2, "no such file")
    code, _, err = run(w, [])
    assert code == 2
    assert "cannot start" in err.text
    assert w.removed_dirs == [DIR]


# --- CM-6, CM-8 ---------------------------------------------------------------------------------


def test_a_passing_law_is_exit_0_with_the_text_report_and_the_directory_removed() -> None:
    w = World()
    passing(w)
    code, out, err = run(w, [])
    assert (code, err.text) == (0, "")
    assert out.text == "PASSED a (5 runs, seed 1)\n"
    assert w.removed_dirs == [DIR]


def test_a_failed_law_is_exit_1() -> None:
    w = World()
    w.child_end = 1
    w.on_start = lambda env: put(w, "b", "failed", FAIL)
    code, out, _ = run(w, [])
    assert code == 1
    assert "FAILED b (check)" in out.text
    assert "replay: LEXLEGIS_SEED=2 lexlegis --law=b" in out.text


def test_the_exit_code_of_the_child_is_never_passed_on() -> None:
    w = World()
    w.child_end = 7
    passing(w)
    code, _, err = run(w, [])
    assert code == 2
    assert "code 7" in err.text


def test_a_failure_and_a_law_that_did_not_run_keep_the_failure_and_its_seed() -> None:
    def start(env: dict[str, str]) -> None:
        put(w, "a_fails", "failed", Report("a_fails", "failed", 31, 9, "check", "m", []))
        put(w, "b_broken", "did not run", cause="lexlegis: configuration error: no actions")

    w = World()
    w.child_end = 1
    w.on_start = start
    code, out, err = run(w, [])
    assert code == 2
    assert "FAILED a_fails" in out.text
    assert "seed 31" in out.text
    assert "law b_broken did not run: lexlegis: configuration error: no actions" in err.text


def test_text_from_laws_is_escaped_on_both_streams() -> None:
    def start(env: dict[str, str]) -> None:
        put(w, "x", "did not run", cause="bad \x1b[31m red \u202e end\nnext")
        put(w, "y", "failed", Report("y", "failed", 1, 1, "check", "m\x1b", []))

    w = World()
    w.on_start = start
    w.child_end = 1
    _, out, err = run(w, [])
    for text in (out.text, err.text):
        assert "\x1b" not in text
        assert "\u202e" not in text
    assert "\\x1b[31m red \\u202e end\\nnext" in err.text
    assert err.text.count("\n") == err.text.count("lexlegis: ")


def test_a_cause_is_cut_at_2000_characters() -> None:
    w = World()
    w.on_start = lambda env: put(w, "x", "did not run", cause="z" * 5000)
    _, _, err = run(w, [])
    (line,) = [ln for ln in err.text.splitlines() if "did not run" in ln]
    assert line.endswith("z" * 100 + "…")
    assert "z" * 2100 not in line


# --- CM-7 ---------------------------------------------------------------------------------------


def test_the_json_file_is_written_for_exit_0_and_1_only() -> None:
    w = World()
    passing(w)
    code, _, _ = run(w, ["--json=out.json"])
    assert code == 0
    doc = json.loads(w.files[CWD / "out.json"])
    assert doc == {"spec": "0.1", "laws": [law_json(PASS)]}
    assert [p.name for p in w.files if p.parent == CWD] == ["out.json"]


def test_no_json_file_for_exit_2() -> None:
    w = World()
    w.child_end = 5
    code, _, _ = run(w, ["--json=out.json"])
    assert code == 2
    assert [p for p in w.files if p.parent == CWD] == []


def test_an_earlier_report_is_removed_before_the_child_starts() -> None:
    w = World()
    w.files[CWD / "out.json"] = b'{"spec": "0.1", "laws": []}'
    seen: list[bool] = []
    w.on_start = lambda env: seen.append((CWD / "out.json") in w.files)
    run(w, ["--json=out.json"])
    assert seen == [False]


def test_another_file_at_the_json_path_stops_the_command_before_any_law() -> None:
    w = World()
    w.files[CWD / "out.json"] = b"mine"
    code, _, err = run(w, ["--json=out.json"])
    assert code == 2
    assert w.started == []
    assert w.files[CWD / "out.json"] == b"mine"
    assert "not a lexlegis report" in err.text


def test_a_file_system_that_refuses_hard_links_gives_exit_2_cannot_write() -> None:
    w = World()
    passing(w)
    w.fail["link"] = OSError(1, "Operation not permitted")
    code, out, err = run(w, ["--json=out.json"])
    assert code == 2
    assert "cannot write" in err.text
    assert "PASSED a" in out.text
    assert [p for p in w.files if p.parent == CWD] == []


def test_a_file_that_appears_during_the_run_stays_and_gives_exit_2() -> None:
    w = World()

    def start(env: dict[str, str]) -> None:
        put(w, "a", "passed", PASS)
        w.files[CWD / "out.json"] = b"theirs"

    w.on_start = start
    code, _, err = run(w, ["--json=out.json"])
    assert code == 2
    assert "cannot write" in err.text
    assert w.files[CWD / "out.json"] == b"theirs"


# --- CM-9 ---------------------------------------------------------------------------------------


def hang(w: World, *, ignores_term: bool = False) -> None:
    w.child_end = None
    w.dies_on_term = not ignores_term
    w.on_start = lambda env: put(w, "a", "started")


def signal_at(w: World, times: list[float]) -> None:
    pending = [100.0 + t for t in times]

    def hook(child: FakeChild) -> None:
        while pending and w.clock.t >= pending[0]:
            pending.pop(0)
            assert w.handler is not None
            w.handler()

    w.at_wait.append(hook)


def test_a_signal_ends_the_child_with_term_and_gives_exit_2_without_json() -> None:
    w = World()
    hang(w)
    signal_at(w, [1.0])
    code, out, err = run(w, ["--json=out.json"])
    assert code == 2
    assert w.child is not None
    assert [c for c, _ in w.child.calls] == ["terminate"]
    assert "interrupted" in err.text
    assert [p for p in w.files if p.parent == CWD] == []
    assert w.removed_dirs == [DIR]
    assert w.handler is None
    assert out.text == ""


def test_a_child_that_ignores_term_is_killed_after_5_seconds() -> None:
    w = World()
    hang(w, ignores_term=True)
    signal_at(w, [1.0])
    w.at_wait.append(
        lambda c: (_ for _ in ()).throw(AssertionError("runs forever")) if w.clock.t > 200 else None
    )
    code, _, _ = run(w, [])
    assert code == 2
    assert w.child is not None
    (term, killed) = [(c, t) for c, t in w.child.calls if c in ("terminate", "kill")][:2]
    assert term[0] == "terminate"
    assert killed[0] == "kill"
    assert 5.0 <= killed[1] - term[1] < 5.5


def test_a_second_signal_after_the_window_ends_the_command_at_once_with_no_report() -> None:
    w = World()
    hang(w, ignores_term=True)
    signal_at(w, [1.0, 2.0])
    code, out, err = run(w, [])
    assert code == 2
    assert out.text == ""
    assert "again" in err.text
    assert w.child is not None
    assert w.child.calls[-1][0] == "kill"
    assert w.child.calls[-1][1] < 100.0 + 3.0
    assert w.removed_dirs == [DIR]


def test_a_repeat_within_500_milliseconds_counts_as_the_first_signal() -> None:
    w = World()
    hang(w, ignores_term=True)
    signal_at(w, [1.0, 1.2])
    code, _, err = run(w, [])
    assert code == 2
    assert "again" not in err.text
    assert w.child is not None
    assert next(t for c, t in w.child.calls if c == "kill") >= 106.0


def test_an_interrupt_after_the_child_ended_cannot_lose_the_rule() -> None:
    w = World()
    passing(w)
    w.runs_for = 1.0
    signal_at(w, [0.5])
    code, _, _ = run(w, ["--json=out.json"])
    assert code == 2
    assert [p for p in w.files if p.parent == CWD] == []


# --- review findings ------------------------------------------------------------------------------


@pytest.mark.parametrize("extra", [0, 1, 3000])
def test_a_cause_is_cut_to_exactly_2000_characters_and_an_ellipsis(extra: int) -> None:
    prefix = "collection error in x: "
    cause = "z" * (2000 - len(prefix) + extra)
    w = World()
    w.on_start = lambda env: put(w, "x", "collection error", cause=cause)
    _, _, err = run(w, [])
    (line,) = [ln for ln in err.text.splitlines() if "collection error" in ln]
    text = line.removeprefix("lexlegis: ")
    assert len(text) == (2000 if extra == 0 else 2001)
    assert text.endswith("…") == (extra > 0)


def test_a_failure_of_the_command_itself_is_exit_2_with_an_escaped_line() -> None:
    w = World()
    w.fail["write"] = OSError("disk \x1b[31m full")
    code, _, err = run(w, [])
    assert code == 2
    assert "the command failed: OSError" in err.text
    assert "\x1b" not in err.text
    assert w.removed_dirs == [DIR]


def test_the_child_starts_in_the_project_directory() -> None:
    w = World()
    passing(w)
    run(w, [])
    assert w.started[0][2] == CWD


def test_the_old_report_is_removed_even_when_there_is_no_laws_directory() -> None:
    w = World()
    w.dirs.discard(CWD / "laws")
    w.files[CWD / "out.json"] = b'{"spec": "0.1", "laws": []}'
    code, _, err = run(w, ["--json=out.json"])
    assert code == 2
    assert "no laws directory" in err.text
    assert (CWD / "out.json") not in w.files
    assert w.started == []


def test_the_child_does_not_see_pythoninspect() -> None:
    w = World()
    passing(w)
    run(w, [], {"PYTHONINSPECT": "1", "PATH": "/bin"})
    assert w.started[0][1]["PATH"] == "/bin"
    assert "PYTHONINSPECT" not in w.started[0][1]
