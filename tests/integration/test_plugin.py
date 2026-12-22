"""CM-1 (the discovery rules that the plugin implements), CM-4 and CM-5, with real pytest.

Each test makes a throwaway project and runs pytest in a child process with the settings of
PRD CM-3: autoload off, `-p lexlegis.pytest_plugin`, `LEXLEGIS_REPORT_DIR` and `LEXLEGIS_LAW`.
"""

import os
import re
from pathlib import Path

import pytest
from throwaway import Run, law, make_project, run_pytest

BOOM = "raise RuntimeError('must not be imported')\n"


def project(tmp_path: Path, files: dict[str, str]) -> Path:
    return make_project(tmp_path / "p", files)


def names(run: Run) -> list[str]:
    return sorted(r["name"] for r in run.records if r["state"] != "collection error")


# --- CM-1 and CM-4: discovery and collection ---------------------------------------------------


def test_every_law_gets_a_found_record_and_an_item_named_by_the_law_name(tmp_path: Path) -> None:
    p = project(
        tmp_path,
        {"laws/wallet.py": law("BalanceNeverNegativeLaw") + law("OtherLaw").split("\n", 3)[3]},
    )
    r = run_pytest(p, args=("laws/", "--collect-only", "-q"))
    assert r.code == 0, r.out + r.err
    assert r.states() == {"balance_never_negative": "found", "other": "found"}
    assert "laws/wallet.py::balance_never_negative" in r.out
    assert "laws/wallet.py::other" in r.out
    assert {x["file"] for x in r.records} == {str(p / "laws" / "wallet.py")}


FOUND = {
    "laws/top.py": law("TopLaw"),
    "laws/a/b/c/deep.py": law("DeepLaw"),
    "laws/build/x.py": law("BuildLaw"),
    "laws/dist/x.py": law("DistLaw"),
    "laws/node_modules/x.py": law("NodeLaw"),
    "laws/venv/x.py": law("VenvLaw"),
    "laws/pkg.egg/x.py": law("EggLaw"),
}
HIDDEN = {
    "laws/_private.py": BOOM,
    "laws/__init__.py": BOOM,
    "laws/_dir/x.py": BOOM,
    "laws/.hidden/x.py": BOOM,
    "laws/.dot.py": BOOM,
    "laws/__pycache__/x.py": BOOM,
    "laws/notes.txt": "not python",
    "laws/data.pyi": BOOM,
    "other/x.py": BOOM,
    "x.py": BOOM,
}


def test_a_law_is_found_at_any_depth_and_under_the_names_pytest_would_skip(tmp_path: Path) -> None:
    r = run_pytest(project(tmp_path, {**FOUND, **HIDDEN}), args=("laws/", "--collect-only", "-q"))
    assert r.code == 0, r.out + r.err
    assert names(r) == ["build", "deep", "dist", "egg", "node", "top", "venv"]


def test_a_link_to_a_directory_is_followed_and_a_loop_is_read_once(tmp_path: Path) -> None:
    p = project(tmp_path, {"laws/a/one.py": law("OneLaw"), "shared/two.py": law("TwoLaw")})
    os.symlink(p / "shared", p / "laws" / "linked")
    os.symlink("..", p / "laws" / "a" / "up")
    os.symlink(p / "laws" / "a", p / "laws" / "a" / "self")
    r = run_pytest(p, args=("laws/", "--collect-only", "-q"))
    assert r.code == 0, r.out + r.err
    assert r.states() == {"one": "found", "two": "found"}


def test_a_broken_link_named_py_is_a_collection_error_and_one_not_named_py_is_not(
    tmp_path: Path,
) -> None:
    p = project(tmp_path, {"laws/ok.py": law("OkLaw")})
    os.symlink(p / "nowhere.py", p / "laws" / "broken.py")
    os.symlink(p / "nowhere.txt", p / "laws" / "broken.txt")
    r = run_pytest(p)
    bad = [x for x in r.records if x["state"] == "collection error"]
    assert [x["name"] for x in bad] == ["laws/broken.py"]
    assert "broken.py" in bad[0]["cause"]
    assert r.states()["ok"] == "found"  # a collection error stops pytest before any law runs
    assert r.code == 2


def test_two_files_with_one_base_name_load_under_module_names_from_their_paths(
    tmp_path: Path,
) -> None:
    def failing(cls: str) -> str:
        return law(cls, ok="False", message_expr="__name__")

    p = project(
        tmp_path,
        {"laws/a_law.py": failing("OneLaw"), "laws/sub/a_law.py": failing("TwoLaw")},
    )
    r = run_pytest(p)
    got = {x["name"]: x["report"]["message"] for x in r.records}
    assert got == {"one": "laws.a_law", "two": "laws.sub.a_law"}


def test_sys_path_is_the_same_before_and_after_the_laws_are_loaded(tmp_path: Path) -> None:
    probe = """
import os, sys
def pytest_configure(config):
    open(os.environ["PROBE_LOG"], "w").write(repr(sys.path))
def pytest_sessionfinish(session):
    open(os.environ["PROBE_LOG"], "a").write("\\n" + repr(sys.path))
"""
    p = project(tmp_path, {"probe.py": probe, "laws/a/x.py": law("XLaw")})
    log = tmp_path / "probe.log"
    r = run_pytest(p, args=("-p", "probe", "laws/"), env={"PROBE_LOG": str(log)})
    assert r.code == 0, r.out + r.err
    before, after = log.read_text().split("\n")
    assert before == after
    assert str(p / "laws") not in before


def test_a_class_is_a_law_only_if_it_is_defined_in_the_file(tmp_path: Path) -> None:
    p = project(
        tmp_path,
        {
            "lawlib.py": law("SharedLaw"),
            "laws/uses.py": law("OwnLaw", top="from lawlib import SharedLaw as Imported"),
        },
    )
    r = run_pytest(p)
    assert r.states() == {"own": "passed"}


def test_a_file_is_imported_once(tmp_path: Path) -> None:
    p = project(
        tmp_path,
        {"laws/x.py": law("XLaw", top="open('imports.log', 'a').write('x')")},
    )
    run_pytest(p)
    run_pytest(p, args=("laws/x.py",))
    assert (p / "imports.log").read_text() == "xx"


def test_two_laws_with_one_name_give_a_record_that_names_both_files(tmp_path: Path) -> None:
    p = project(tmp_path, {"laws/a.py": law("SameLaw"), "laws/b/b.py": law("SameLaw")})
    r = run_pytest(p)
    bad = [x for x in r.records if x["state"] == "collection error"]
    assert len(bad) == 1
    assert bad[0]["name"] == "same"
    assert str(p / "laws" / "a.py") in bad[0]["cause"]
    assert str(p / "laws" / "b" / "b.py") in bad[0]["cause"]
    assert "passed" not in r.states().values()


def test_two_laws_with_one_name_in_one_file_give_one_record(tmp_path: Path) -> None:
    p = project(
        tmp_path,
        {
            "laws/a.py": law("SameLaw")
            + "\nclass Same_Law(SameLaw): pass\n\nclass Same(SameLaw): pass\n"
        },
    )
    r = run_pytest(p)
    assert [x["name"] for x in r.records if x["state"] == "collection error"] == ["same"]


def test_a_file_that_fails_to_import_is_one_record_and_one_error(tmp_path: Path) -> None:
    p = project(
        tmp_path, {"laws/ok.py": law("OkLaw"), "laws/bad.py": "raise RuntimeError('import-boom')\n"}
    )
    r = run_pytest(p)
    bad = [x for x in r.records if x["state"] == "collection error"]
    assert len(bad) == 1
    assert bad[0]["name"] == "laws/bad.py"
    assert "import-boom" in bad[0]["cause"]
    assert len(re.findall(r"ERROR collecting", r.out)) == 1
    assert r.code == 2


def test_a_file_that_exits_at_import_is_a_collection_error(tmp_path: Path) -> None:
    p = project(tmp_path, {"laws/bad.py": "import sys\nsys.exit(0)\n"})
    r = run_pytest(p)
    assert [x["state"] for x in r.records] == ["collection error"]
    assert r.code == 2


def test_a_law_name_that_is_not_ascii_is_a_collection_error(tmp_path: Path) -> None:
    p = project(tmp_path, {"laws/a.py": law("PruefungLaw").replace("Pruefung", "Prüfung")})
    r = run_pytest(p)
    assert [x["state"] for x in r.records] == ["collection error"]


def test_laws_run_one_at_a_time_in_order_of_name(tmp_path: Path) -> None:
    p = project(
        tmp_path,
        {
            "laws/a.py": law("ZuluLaw") + law("MikeLaw").split("\n", 3)[3],
            "laws/z.py": law("AlphaLaw"),
        },
    )
    r = run_pytest(p, args=("laws/", "-v"))
    order = re.findall(r"::(\w+) PASSED", r.out)
    assert order == ["alpha", "mike", "zulu"]


# --- CM-5: running a law -----------------------------------------------------------------------


def test_a_passed_law_has_a_passed_record_with_its_report(tmp_path: Path) -> None:
    r = run_pytest(
        project(tmp_path, {"laws/a.py": law("OkLaw", runs=4)}), env={"LEXLEGIS_SEED": "7"}
    )
    assert r.code == 0, r.out + r.err
    (rec,) = r.records
    assert rec["v"] == 1
    assert rec["state"] == "passed"
    assert rec["report"]["seed"] == 7
    assert rec["report"]["runs"] == 4
    assert rec["report"]["status"] == "passed"


def test_a_failed_law_fails_its_item_with_the_text_report_and_has_a_failed_record(
    tmp_path: Path,
) -> None:
    r = run_pytest(project(tmp_path, {"laws/a.py": law("BadLaw", ok="False", message="it broke")}))
    assert r.code == 1
    (rec,) = r.records
    assert rec["state"] == "failed"
    assert rec["report"]["reason"] == "check"
    assert rec["report"]["message"] == "it broke"
    assert "FAILED bad (check)" in r.out
    assert "replay: LEXLEGIS_SEED=" in r.out


def test_a_law_that_the_filter_does_not_select_is_filtered_and_passes(tmp_path: Path) -> None:
    p = project(
        tmp_path,
        {"laws/a.py": law("OneLaw", ok="False"), "laws/b.py": law("TwoLaw")},
    )
    r = run_pytest(p, law_filter="two")
    assert r.code == 0, r.out + r.err
    assert r.states() == {"one": "filtered", "two": "passed"}


def test_the_first_hook_failure_stops_the_laws_after_it(tmp_path: Path) -> None:
    boom = 'raise RuntimeError("hook-boom")'
    p = project(
        tmp_path,
        {
            "laws/z.py": law("AlphaLaw", before=boom),
            "laws/a.py": law("BravoLaw") + law("CharlieLaw").split("\n", 3)[3],
        },
    )
    r = run_pytest(p)
    assert r.code == 1
    assert r.states() == {"alpha": "did not run", "bravo": "did not run", "charlie": "did not run"}
    first = next(x for x in r.records if x["name"] == "alpha")
    assert "before_run" in first["cause"]
    assert "hook-boom" in first["cause"]
    assert "earlier" not in first
    for later in ("bravo", "charlie"):
        rec = next(x for x in r.records if x["name"] == later)
        assert "alpha" in rec["cause"]
    assert r.stop_file() == "alpha"


def test_a_hook_failure_keeps_the_failure_found_before_it(tmp_path: Path) -> None:
    p = project(
        tmp_path,
        {
            "laws/a.py": law(
                "AlphaLaw", ok="False", message="found it", after='raise OSError("late")'
            )
        },
    )
    r = run_pytest(p)
    (rec,) = r.records
    assert rec["state"] == "did not run"
    assert rec["earlier"]["message"] == "found it"
    assert rec["earlier"]["status"] == "failed"
    assert "late" in rec["cause"]


def test_a_configuration_error_is_did_not_run_and_stops_nothing(tmp_path: Path) -> None:
    p = project(
        tmp_path,
        {
            "laws/a.py": law("AlphaLaw", runs=0),
            "laws/b.py": law("BravoLaw"),
        },
    )
    r = run_pytest(p)
    assert r.code == 1
    assert r.states() == {"alpha": "did not run", "bravo": "passed"}
    assert "runs" in next(x for x in r.records if x["name"] == "alpha")["cause"]
    assert r.stop_file() is None


def test_a_bad_seed_is_did_not_run(tmp_path: Path) -> None:
    r = run_pytest(project(tmp_path, {"laws/a.py": law("AlphaLaw")}), env={"LEXLEGIS_SEED": "x1"})
    assert r.states() == {"alpha": "did not run"}
    assert "LEXLEGIS_SEED" in r.records[0]["cause"]


@pytest.mark.parametrize(
    ("call", "code", "word"),
    [
        ("pytest.fail('stop here')", 1, "failed"),
        ("pytest.skip('not today')", 0, "skipped"),
        ("pytest.exit('leave', returncode=3)", 3, "leave"),
    ],
)
def test_pytest_fail_skip_and_exit_inside_a_law_leave_the_record_at_started(
    tmp_path: Path, call: str, code: int, word: str
) -> None:
    src = law("OneLaw", top="import pytest").replace(
        'action("tick", {}, lambda: None)', f'action("tick", {{}}, lambda: {call})'
    )
    r = run_pytest(project(tmp_path, {"laws/a.py": src}))
    assert r.states() == {"one": "started"}
    assert r.code == code, r.out + r.err
    assert word in r.out + r.err


def test_without_a_record_directory_the_plugin_writes_nothing_and_laws_are_ordinary_tests(
    tmp_path: Path,
) -> None:
    p = project(
        tmp_path,
        {"laws/a.py": law("OneLaw"), "laws/b.py": law("TwoLaw", ok="False", message="plain")},
    )
    r = run_pytest(p, report=False, env={"LEXLEGIS_LAW": "one"})
    assert r.code == 1
    assert list(r.report_dir.iterdir()) == []
    assert "FAILED two (check)" in r.out
    assert "1 passed" in r.out
    assert "1 failed" in r.out


@pytest.mark.parametrize("mode", [0o777, 0o750, 0o705])
def test_a_record_directory_that_others_can_use_is_a_usage_error(tmp_path: Path, mode: int) -> None:
    p = project(tmp_path, {"laws/a.py": law("OneLaw")})
    scratch = tmp_path / "loose"
    scratch.mkdir()
    scratch.chmod(mode)
    r = run_pytest(p, env={"LEXLEGIS_REPORT_DIR": str(scratch)})
    assert r.code == 4
    assert "record directory" in r.err
    assert list(scratch.iterdir()) == []


def test_a_missing_record_directory_is_a_usage_error(tmp_path: Path) -> None:
    p = project(tmp_path, {"laws/a.py": law("OneLaw")})
    r = run_pytest(p, env={"LEXLEGIS_REPORT_DIR": str(tmp_path / "missing")})
    assert r.code == 4
    assert "record directory" in r.err


def test_the_failure_text_of_a_hook_has_no_raw_control_character(tmp_path: Path) -> None:
    boom = r'raise RuntimeError("\x1b[31mred \u202e")'
    r = run_pytest(project(tmp_path, {"laws/a.py": law("AlphaLaw", before=boom)}))
    assert r.code == 1
    assert "\x1b" not in r.out + r.err
    assert "\u202e" not in r.out + r.err
    assert "\\x1b[31mred \\u202e" in r.out
