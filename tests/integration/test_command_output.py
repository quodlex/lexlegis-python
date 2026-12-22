"""CM-8: the text output of the command."""

from pathlib import Path

from throwaway import law, lexlegis, make_project

ESCAPES = "x\x1b[31mred\u202eflip\nnext"


def project(tmp_path: Path, files: dict[str, str]) -> Path:
    return make_project(tmp_path / "p", files)


def test_the_report_lists_each_finished_law_in_order_of_name_with_a_replay_line(
    tmp_path: Path,
) -> None:
    p = project(
        tmp_path,
        {
            "laws/z.py": law("ZLaw"),
            "laws/a.py": law("MiddleLaw", ok="False", message="broke"),
            "laws/b.py": law("AFirstLaw"),
        },
    )
    r = lexlegis(p, env={"LEXLEGIS_SEED": "77"})
    assert r.code == 1
    assert r.report == (
        "PASSED a_first (3 runs, seed 77)\n"
        "FAILED middle (check)\n"
        "  broke\n"
        "  seed 77, 2 runs\n"
        "  replay: LEXLEGIS_SEED=77 lexlegis --law=middle\n"
        "PASSED z (3 runs, seed 77)\n"
    )
    assert r.err == ""


def test_a_message_with_control_characters_is_escaped_on_standard_output(tmp_path: Path) -> None:
    p = project(tmp_path, {"laws/a.py": law("AFailLaw", ok="False", message_expr=repr(ESCAPES))})
    r = lexlegis(p)
    assert r.code == 1
    assert "x\\x1b[31mred\\u202eflip\\nnext" in r.report
    assert "\x1b" not in r.report
    assert "\u202e" not in r.report


def test_the_cause_of_a_hook_failure_is_escaped_names_the_law_hook_and_seed(
    tmp_path: Path,
) -> None:
    src = law("AHookLaw", before=f"raise RuntimeError({ESCAPES!r})")
    r = lexlegis(project(tmp_path, {"laws/a.py": src}), env={"LEXLEGIS_SEED": "4242"})
    assert r.code == 2
    assert "\x1b" not in r.err
    assert "\u202e" not in r.err
    assert "law a_hook, before_run: RuntimeError: x\\x1b[31mred\\u202eflip\\nnext" in r.err
    assert "(seed 4242)" in r.err
    assert r.err.count("\n") == len(r.err.splitlines())


def test_a_file_path_with_control_characters_is_escaped_on_standard_error(tmp_path: Path) -> None:
    p = project(
        tmp_path,
        {"laws/a\x1b[1mb.py": law("SameLaw"), "laws/c\u202ed.py": law("SameLaw")},
    )
    r = lexlegis(p)
    assert r.code == 2
    assert "\x1b" not in r.err
    assert "\u202e" not in r.err
    assert "a\\x1b[1mb.py" in r.err
    assert "c\\u202ed.py" in r.err


def test_a_long_cause_is_cut_at_2000_characters(tmp_path: Path) -> None:
    src = law("AHookLaw", before="raise RuntimeError('z' * 9000)")
    r = lexlegis(project(tmp_path, {"laws/a.py": src}))
    assert r.code == 2
    (line,) = [ln for ln in r.err.splitlines() if "a_hook" in ln]
    assert line.endswith("…")
    assert 2000 < len(line) < 2100


def test_the_output_of_the_child_is_passed_on_unchanged_before_the_report(tmp_path: Path) -> None:
    conftest = (
        "import sys\n"
        "def pytest_report_header(config): return 'HEADER \\x1b[0m RAW'\n"
        "def pytest_configure(config): sys.__stderr__.write('RAW-STDERR \\x1b[0m\\n')\n"
    )
    p = project(tmp_path, {"laws/a.py": law("APassLaw"), "conftest.py": conftest})
    r = lexlegis(p)
    assert r.code == 0, r.out + r.err
    assert "HEADER \x1b[0m RAW" in r.out
    assert "RAW-STDERR \x1b[0m\n" in r.err
    assert r.out.index("HEADER") < r.out.index("PASSED a_pass")
    assert r.out.endswith("PASSED a_pass (3 runs, seed " + r.out.rsplit("seed ", 1)[1])


def test_a_law_that_printed_text_shows_it_when_it_failed(tmp_path: Path) -> None:
    src = law("AFailLaw", ok="[print('SAID-BY-LAW'), False][1]")
    r = lexlegis(project(tmp_path, {"laws/a.py": src}))
    assert r.code == 1
    assert "SAID-BY-LAW" in r.out
