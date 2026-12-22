"""CM-7: the `--json` file, through the real command."""

import json
import os
import stat
from pathlib import Path
from typing import Any

import pytest
from throwaway import law, lexlegis, make_project

MARK = "open('ran.txt', 'a').write('x')"


def project(tmp_path: Path, extra: dict[str, str] | None = None, **kw: Any) -> Path:
    files = {"laws/a.py": law("AOkLaw", top=MARK, **kw), **(extra or {})}
    return make_project(tmp_path / "p", files)


def stray(p: Path) -> list[str]:
    return sorted(n for n in os.listdir(p) if n not in ("laws", "ran.txt", "out.json"))


def test_the_report_is_written_with_mode_0600_and_no_temporary_file_stays(tmp_path: Path) -> None:
    p = project(tmp_path)
    r = lexlegis(p, "--json=out.json")
    assert r.code == 0, r.out + r.err
    assert stat.S_IMODE(os.stat(p / "out.json").st_mode) == 0o600
    doc = json.loads((p / "out.json").read_text())
    assert doc["spec"] == "0.1"
    assert [x["name"] for x in doc["laws"]] == ["a_ok"]
    assert stray(p) == []
    assert os.stat(p / "out.json").st_nlink == 1


def test_a_failed_law_gives_exit_1_and_a_file(tmp_path: Path) -> None:
    p = project(tmp_path, ok="False", message="bad")
    r = lexlegis(p, "--json=out.json")
    assert r.code == 1
    assert r.json()["laws"][0]["status"] == "failed"


def test_an_earlier_report_is_replaced(tmp_path: Path) -> None:
    p = project(tmp_path, {"out.json": '{"spec": "0.1", "laws": []}\n'})
    r = lexlegis(p, "--json=out.json")
    assert r.code == 0
    assert r.json()["laws"] != []


def test_an_earlier_report_is_removed_before_a_law_runs_and_stays_gone_on_exit_2(
    tmp_path: Path,
) -> None:
    p = project(
        tmp_path,
        {
            "out.json": '{"spec": "0.1", "laws": []}\n',
            "laws/b.py": law("BBrokenLaw").replace("return [action", "return [] and [action"),
        },
    )
    r = lexlegis(p, "--json=out.json")
    assert r.code == 2
    assert not (p / "out.json").exists()
    assert stray(p) == []


@pytest.mark.parametrize(
    "content", ["", "hello", "[]", '{"spec": "0.1"}', '{"spec": "0.1", "laws": [], "x": 1}', "null"]
)
def test_any_other_file_is_kept_and_no_law_runs(tmp_path: Path, content: str) -> None:
    p = project(tmp_path, {"out.json": content})
    r = lexlegis(p, "--json=out.json")
    assert r.code == 2
    assert (p / "out.json").read_text() == content
    assert not (p / "ran.txt").exists()
    assert "not a lexlegis report" in r.err
    assert r.left_over() == []


def test_a_directory_at_the_path_is_kept_and_no_law_runs(tmp_path: Path) -> None:
    p = project(tmp_path, {"out.json/inner.txt": "x"})
    r = lexlegis(p, "--json=out.json")
    assert r.code == 2
    assert (p / "out.json" / "inner.txt").read_text() == "x"
    assert not (p / "ran.txt").exists()


@pytest.mark.parametrize("target", ["report", "missing"])
def test_a_link_at_the_path_is_kept_even_if_it_points_to_a_report(
    tmp_path: Path, target: str
) -> None:
    p = project(tmp_path, {"real.json": '{"spec": "0.1", "laws": []}\n'})
    os.symlink(p / ("real.json" if target == "report" else "nowhere.json"), p / "out.json")
    r = lexlegis(p, "--json=out.json")
    assert r.code == 2
    assert os.path.islink(p / "out.json")
    assert (p / "real.json").read_text() == '{"spec": "0.1", "laws": []}\n'
    assert not (p / "ran.txt").exists()


def test_a_path_in_a_missing_directory_is_exit_2_and_no_directory_is_made(tmp_path: Path) -> None:
    p = project(tmp_path)
    r = lexlegis(p, "--json=missing/dir/out.json")
    assert r.code == 2
    assert not (p / "missing").exists()
    assert not (p / "ran.txt").exists()
    assert "directory" in r.err


def test_a_directory_that_cannot_be_written_is_exit_2_before_any_law(tmp_path: Path) -> None:
    p = project(tmp_path, {"ro/keep.txt": "x"})
    (p / "ro").chmod(0o500)
    try:
        if os.access(p / "ro", os.W_OK):
            pytest.skip("the user can write to a read-only directory (root)")
        r = lexlegis(p, "--json=ro/out.json")
        assert r.code == 2
        assert not (p / "ran.txt").exists()
    finally:
        (p / "ro").chmod(0o700)


def test_a_file_that_appears_during_the_run_stays_and_gives_exit_2_cannot_write(
    tmp_path: Path,
) -> None:
    p = project(tmp_path, ok="[open('out.json', 'w').write('theirs'), True][1]")
    r = lexlegis(p, "--json=out.json")
    assert r.code == 2
    assert (p / "out.json").read_text() == "theirs"
    assert "cannot write" in r.err
    assert stray(p) == []
    assert "PASSED a_ok" in r.report


def test_the_path_may_be_absolute_and_in_another_directory(tmp_path: Path) -> None:
    p = project(tmp_path)
    out = tmp_path / "elsewhere"
    out.mkdir()
    r = lexlegis(p, f"--json={out / 'r.json'}")
    assert r.code == 0
    assert (out / "r.json").is_file()


def test_no_json_option_writes_no_file(tmp_path: Path) -> None:
    p = project(tmp_path)
    assert lexlegis(p).code == 0
    assert stray(p) == []
    assert not (p / "out.json").exists()


def test_an_old_report_is_removed_when_there_is_no_laws_directory(tmp_path: Path) -> None:
    p = make_project(tmp_path / "p", {"readme.txt": "x"})
    (p / "o.json").write_text('{"spec":"0.1","laws":[]}')
    r = lexlegis(p, "--json=o.json")
    assert r.code == 2
    assert not (p / "o.json").exists()
