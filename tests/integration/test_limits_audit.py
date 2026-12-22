"""HR-3: probes of the limits in doc/guide/limits.md that no other test covers."""

from pathlib import Path

import pytest
from throwaway import law, lexlegis, make_project, run_pytest

# A later law rewrites the record of an earlier failed law. The record directory is not secret
# from project code, but pytest still reports the failed test, so the command can tell.
FORGER = """
import json, glob
def forge():
    for f in glob.glob(os.environ['LEXLEGIS_REPORT_DIR'] + '/*.json'):
        r = json.load(open(f))
        if r.get('state') == 'failed':
            r['state'] = 'passed'
            json.dump(r, open(f, 'w'))
"""


def test_project_code_that_rewrites_a_failed_record_cannot_hide_a_failure(tmp_path: Path) -> None:
    files = {
        "laws/a.py": law("AFailLaw", ok="False"),
        "laws/z.py": law("ZForgerLaw", top=FORGER, after="forge()"),
    }
    r = lexlegis(make_project(tmp_path / "p", files))
    assert r.code == 2, r.out + r.err
    assert "no failed law record explains" in r.err


@pytest.mark.parametrize("hook", ["before", "after"])
@pytest.mark.parametrize("call", ["pytest.skip('s')", "pytest.fail('f')", "pytest.exit('e')"])
def test_a_pytest_outcome_raised_in_a_reset_hook_is_exit_2(
    tmp_path: Path, hook: str, call: str
) -> None:
    src = law(
        "AHookLaw",
        top="import pytest",
        before=call if hook == "before" else "pass",
        after=call if hook == "after" else "pass",
    )
    r = lexlegis(make_project(tmp_path / "p", {"laws/a.py": src}))
    assert r.code == 2, r.out + r.err


def test_a_report_with_non_ascii_text_survives_an_ascii_terminal(tmp_path: Path) -> None:
    src = law("AFailLaw", ok="False", message="h\u00e9llo \U0001f600")
    p = make_project(tmp_path / "p", {"laws/a.py": src})
    r = lexlegis(p, env={"PYTHONIOENCODING": "ascii", "LC_ALL": "C"})
    assert r.code == 1, r.out + r.err
    assert "Traceback" not in r.err


def test_plain_pytest_is_green_when_a_conftest_skips_a_law_and_dup_names_are_not_seen(
    tmp_path: Path,
) -> None:
    skip = "import pytest\ndef pytest_collection_modifyitems(items):\n"
    skip += "    for i in items: i.add_marker(pytest.mark.skip)\n"
    p = make_project(
        tmp_path / "p",
        {"laws/a.py": law("ADupLaw", ok="False"), "laws/b.py": law("ADupLaw"), "conftest.py": skip},
    )
    r = run_pytest(
        p, autoload=True, report=False, plugin=False, config=["-p", "no:cacheprovider"],
        args=("laws/",),
    )  # fmt: skip
    assert r.code == 0, r.out + r.err
    cmd = lexlegis(p)
    assert cmd.code == 2, cmd.out + cmd.err
