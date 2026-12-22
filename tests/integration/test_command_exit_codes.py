"""CM-6: the exit code comes only from the end state of the child and the records."""

from pathlib import Path

import pytest
from throwaway import law, lexlegis, make_project

PASSING = law("APassLaw")
FAILING = law("BFailLaw", ok="False", message="bad")
OTHER = {"laws/b.py": FAILING}


def project(tmp_path: Path, files: dict[str, str]) -> Path:
    return make_project(tmp_path / "p", files)


def test_all_laws_passed_is_exit_0(tmp_path: Path) -> None:
    r = lexlegis(project(tmp_path, {"laws/a.py": PASSING}))
    assert r.code == 0, r.out + r.err
    assert r.err == ""


def test_a_failed_law_is_exit_1(tmp_path: Path) -> None:
    r = lexlegis(project(tmp_path, {"laws/a.py": PASSING, **OTHER}))
    assert r.code == 1, r.out + r.err
    assert r.err == ""


def test_the_child_exit_code_of_pytest_is_never_passed_on(tmp_path: Path) -> None:
    # pytest gives 1 here as well: only the failed record makes it exit 1 for the command.
    r = lexlegis(project(tmp_path, {"laws/a.py": FAILING}))
    assert r.code == 1


@pytest.mark.parametrize(
    "conftest",
    [
        # skipped
        "import pytest\ndef pytest_collection_modifyitems(items):\n"
        "    for i in items: i.add_marker(pytest.mark.skip)\n",
        # xfail, a law that passes and a law that fails
        "import pytest\ndef pytest_collection_modifyitems(items):\n"
        "    for i in items: i.add_marker(pytest.mark.xfail)\n",
        # deselected
        "def pytest_collection_modifyitems(items, config):\n"
        "    config.hook.pytest_deselected(items=items[:])\n    items[:] = []\n",
        # an error in teardown
        "def pytest_runtest_teardown(item):\n    raise RuntimeError('teardown')\n",
        # an error in setup
        "def pytest_runtest_setup(item):\n    raise RuntimeError('setup')\n",
        # the plugin forces the exit status of pytest
        "def pytest_sessionfinish(session, exitstatus):\n    session.exitstatus = 1\n",
        "def pytest_sessionfinish(session, exitstatus):\n    session.exitstatus = 5\n",
        # an error outside a law
        "def pytest_collection_finish(session):\n    raise RuntimeError('outside')\n",
    ],
    ids=["skip", "xfail", "deselect", "teardown", "setup", "status1", "status5", "outside"],
)  # fmt: skip
def test_a_conftest_that_hides_a_law_or_a_result_can_never_give_exit_0(
    tmp_path: Path, conftest: str
) -> None:
    p = project(tmp_path, {"laws/a.py": PASSING, "conftest.py": conftest})
    r = lexlegis(p, "--json=out.json")
    assert r.code == 2, r.out + r.err
    assert not (p / "out.json").exists()


@pytest.mark.parametrize(
    "conftest",
    [
        "def pytest_sessionfinish(session, exitstatus):\n    session.exitstatus = 0\n",
        "import os\ndef pytest_sessionfinish(session, exitstatus):\n    os._exit(0)\n",
    ],
    ids=["status0", "exit0"],
)
def test_a_conftest_that_forces_exit_0_cannot_hide_a_failed_law(
    tmp_path: Path, conftest: str
) -> None:
    p = project(tmp_path, {"laws/a.py": FAILING, "conftest.py": conftest})
    r = lexlegis(p, "--json=out.json")
    assert r.code == 2, r.out + r.err
    assert not (p / "out.json").exists()
    assert "FAILED b_fail (check)" in r.report


def test_an_xfail_law_that_passes_is_exit_2(tmp_path: Path) -> None:
    conftest = (
        "import pytest\ndef pytest_collection_modifyitems(items):\n"
        "    for i in items: i.add_marker(pytest.mark.xfail(strict=False))\n"
    )
    r = lexlegis(project(tmp_path, {"laws/a.py": PASSING, "conftest.py": conftest}))
    assert r.code == 2, r.out + r.err


@pytest.mark.parametrize("call", ["pytest.fail('x')", "pytest.skip('x')", "pytest.exit('x')"])
def test_a_law_that_calls_pytest_fail_skip_or_exit_is_exit_2(tmp_path: Path, call: str) -> None:
    src = law("AFailLaw", top="import pytest", ok=f"[{call}, True][1]")
    r = lexlegis(project(tmp_path, {"laws/a.py": src}))
    assert r.code == 2, r.out + r.err
    assert "a_fail" in r.err


def test_a_law_that_could_not_be_created_is_exit_2_and_names_the_law(tmp_path: Path) -> None:
    src = law("ABrokenLaw").replace(
        "def actions(self): return [", "def actions(self): return [] and ["
    )
    r = lexlegis(
        project(tmp_path, {"laws/a.py": src, "laws/b.py": PASSING.replace("APass", "BPass")})
    )
    assert r.code == 2
    assert "a_broken" in r.err


def test_a_failure_and_a_law_that_did_not_run_is_exit_2_with_the_failure_and_its_seed(
    tmp_path: Path,
) -> None:
    broken = law("BBrokenLaw", before="raise RuntimeError('hook')")
    p = project(tmp_path, {"laws/a.py": law("AFailsLaw", ok="False"), "laws/b.py": broken})
    r = lexlegis(p, "--json=out.json", env={"LEXLEGIS_SEED": "99"})
    assert r.code == 2
    assert "FAILED a_fails (check)" in r.report
    assert "seed 99" in r.report
    assert "b_broken" in r.err
    assert "hook" in r.err
    assert not (p / "out.json").exists()


def test_a_hook_failure_after_a_failure_keeps_that_failure_in_the_text(tmp_path: Path) -> None:
    src = law(
        "AHookLaw",
        ok="False",
        after="raise RuntimeError('cleanup') if os.environ.get('X') is None else None",
    )
    r = lexlegis(project(tmp_path, {"laws/a.py": src}), env={"LEXLEGIS_SEED": "5"})
    assert r.code == 2
    assert "FAILED a_hook (check)" in r.report
    assert "LEXLEGIS_SEED=5 lexlegis --law=a_hook" in r.report


FORGERIES = {
    "garbage": "open(os.path.join(d, 'x.json'), 'w').write('{not json')",
    "unknown version": "open(os.path.join(d, 'x.json'), 'w').write("
    '\'{"v": 99, "state": "passed", "name": "z", "file": "f"}\')',
    "truncated": "open(os.path.join(d, 'x.json'), 'w').write('{\"v\": 1, \"sta')",
    "not an object": "open(os.path.join(d, 'x.json'), 'w').write('[1]')",
}


@pytest.mark.parametrize("kind", sorted(FORGERIES))
def test_a_record_that_cannot_be_read_is_exit_2(tmp_path: Path, kind: str) -> None:
    top = "d = os.environ['LEXLEGIS_REPORT_DIR']\n" + FORGERIES[kind]
    r = lexlegis(project(tmp_path, {"laws/a.py": law("APassLaw", top=top)}))
    assert r.code == 2, r.out + r.err
    assert "x.json" in r.err


def test_other_files_in_the_record_directory_are_ignored(tmp_path: Path) -> None:
    top = "open(os.path.join(os.environ['LEXLEGIS_REPORT_DIR'], 'notes.txt'), 'w').write('x')"
    r = lexlegis(project(tmp_path, {"laws/a.py": law("APassLaw", top=top)}))
    assert r.code == 0, r.out + r.err


def test_a_law_that_removes_the_record_directory_gives_exit_2_not_a_traceback(
    tmp_path: Path,
) -> None:
    top = "import os, shutil; shutil.rmtree(os.environ['LEXLEGIS_REPORT_DIR'])"
    p = make_project(tmp_path / "p", {"laws/a.py": law("AOkLaw", top=top)})
    r = lexlegis(p)
    assert r.code == 2
    assert "Traceback" not in r.err
    assert "lexlegis:" in r.err
    assert r.left_over() == []
