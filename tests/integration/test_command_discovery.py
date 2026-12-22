"""CM-1 through the command: what is a law file, a law and a law name, and the exit code 2 cases."""

import os
from pathlib import Path

import pytest
from throwaway import law, lexlegis, make_project

BOOM = "raise RuntimeError('must not be imported')\n"


def names(out: str) -> list[str]:
    return sorted(ln.split()[1] for ln in out.splitlines() if ln.startswith("PASSED "))


def test_every_py_file_under_laws_at_any_depth_is_a_law_file(tmp_path: Path) -> None:
    p = make_project(
        tmp_path / "p",
        {
            "laws/top.py": law("TopLaw"),
            "laws/a/b/c/deep.py": law("DeepLaw"),
            "laws/build/x.py": law("BuildLaw"),
            "laws/dist/x.py": law("DistLaw"),
            "laws/node_modules/x.py": law("NodeLaw"),
            "laws/venv/x.py": law("VenvLaw"),
            "laws/pkg.egg/x.py": law("EggLaw"),
            "laws/_private.py": BOOM,
            "laws/__init__.py": BOOM,
            "laws/_dir/x.py": BOOM,
            "laws/.hidden/x.py": BOOM,
            "laws/.dot.py": BOOM,
            "laws/notes.txt": "not python",
            "other/x.py": BOOM,
        },
    )
    r = lexlegis(p)
    assert r.code == 0, r.out + r.err
    assert names(r.report) == ["build", "deep", "dist", "egg", "node", "top", "venv"]


def test_a_law_class_that_a_file_only_imports_is_not_a_law(tmp_path: Path) -> None:
    p = make_project(
        tmp_path / "p",
        {
            "lawlib.py": law("SharedLaw"),
            "laws/uses.py": law("OwnLaw", top="from lawlib import SharedLaw"),
        },
    )
    r = lexlegis(p)
    assert r.code == 0, r.out + r.err
    assert names(r.report) == ["own"]


def test_the_code_of_the_project_is_importable_from_a_law(tmp_path: Path) -> None:
    p = make_project(
        tmp_path / "p",
        {
            "app/__init__.py": "VALUE = 7\n",
            "laws/a.py": law("ALaw", ok="app.VALUE == 7", top="import app"),
        },
    )
    assert lexlegis(p).code == 0


def test_a_directory_link_is_followed_and_a_loop_is_read_once(tmp_path: Path) -> None:
    p = make_project(
        tmp_path / "p", {"laws/a/one.py": law("OneLaw"), "shared/two.py": law("TwoLaw")}
    )
    os.symlink(p / "shared", p / "laws" / "linked")
    os.symlink("..", p / "laws" / "a" / "up")
    r = lexlegis(p)
    assert r.code == 0, r.out + r.err
    assert names(r.report) == ["one", "two"]


def test_a_broken_link_named_py_is_exit_2_with_its_name(tmp_path: Path) -> None:
    p = make_project(tmp_path / "p", {"laws/ok.py": law("OkLaw")})
    os.symlink(p / "nowhere.py", p / "laws" / "broken.py")
    r = lexlegis(p)
    assert r.code == 2
    assert "broken.py" in r.err


def test_no_laws_directory_is_exit_2_and_runs_nothing(tmp_path: Path) -> None:
    p = make_project(tmp_path / "p", {"other/x.py": BOOM})
    r = lexlegis(p, "--json=out.json")
    assert r.code == 2
    assert "laws" in r.err
    assert not (p / "out.json").exists()
    assert r.left_over() == []


def test_a_laws_directory_with_no_law_is_exit_2(tmp_path: Path) -> None:
    p = make_project(tmp_path / "p", {"laws/helper.py": "X = 1\n", "laws/sub/other.py": "Y = 2\n"})
    r = lexlegis(p)
    assert r.code == 2
    assert "no law" in r.err


def test_an_empty_laws_directory_is_exit_2(tmp_path: Path) -> None:
    p = make_project(tmp_path / "p", {})
    (p / "laws").mkdir()
    assert lexlegis(p).code == 2


def test_laws_that_is_a_file_is_exit_2(tmp_path: Path) -> None:
    p = make_project(tmp_path / "p", {"laws": law("ALaw")})
    assert lexlegis(p).code == 2


def test_two_laws_with_one_name_in_two_files_are_exit_2_naming_both_files(tmp_path: Path) -> None:
    p = make_project(tmp_path / "p", {"laws/a.py": law("SameLaw"), "laws/sub/b.py": law("SameLaw")})
    r = lexlegis(p, "--json=out.json")
    assert r.code == 2
    assert "two laws are named same" in r.err
    assert str(p / "laws" / "a.py") in r.err
    assert str(p / "laws" / "sub" / "b.py") in r.err
    assert "PASSED same" not in r.out
    assert not (p / "out.json").exists()


def test_two_laws_with_one_name_are_exit_2_also_with_the_law_option(tmp_path: Path) -> None:
    p = make_project(
        tmp_path / "p",
        {"laws/a.py": law("SameLaw"), "laws/b.py": law("SameLaw"), "laws/c.py": law("OtherLaw")},
    )
    assert lexlegis(p, "--law=other").code == 2


def test_the_same_file_name_in_two_directories_is_fine(tmp_path: Path) -> None:
    p = make_project(
        tmp_path / "p", {"laws/a/x_law.py": law("OneLaw"), "laws/b/x_law.py": law("TwoLaw")}
    )
    r = lexlegis(p)
    assert r.code == 0, r.out + r.err
    assert names(r.report) == ["one", "two"]


def test_a_file_that_fails_to_import_is_exit_2_with_the_error_and_runs_no_law(
    tmp_path: Path,
) -> None:
    p = make_project(
        tmp_path / "p",
        {"laws/ok.py": law("OkLaw"), "laws/bad.py": "raise RuntimeError('import-boom')\n"},
    )
    r = lexlegis(p, "--json=out.json")
    assert r.code == 2
    assert "import-boom" in r.err
    assert "bad.py" in r.err
    assert not (p / "out.json").exists()


@pytest.mark.parametrize("source", ["import sys\nsys.exit(0)\n", "import sys\nsys.exit(3)\n"])
def test_a_file_that_exits_at_import_is_exit_2(tmp_path: Path, source: str) -> None:
    p = make_project(tmp_path / "p", {"laws/bad.py": source})
    assert lexlegis(p).code == 2


def test_a_class_name_that_is_not_ascii_is_exit_2(tmp_path: Path) -> None:
    p = make_project(
        tmp_path / "p", {"laws/a.py": law("PruefungLaw").replace("Pruefung", "Prüfung")}
    )
    assert lexlegis(p).code == 2


def test_a_class_defined_twice_in_one_file_is_exit_2_in_both_orders(tmp_path: Path) -> None:
    bad = law("GoodLaw", ok="False", message="bad")
    ok = law("GoodLaw")
    for order, files in (("bad first", bad + ok), ("ok first", ok + bad)):
        p = make_project(tmp_path / order.replace(" ", "-"), {"laws/a.py": files})
        r = lexlegis(p)
        assert r.code == 2, order + r.out + r.err
        assert "GoodLaw" in r.err, order


def test_a_fifo_named_like_a_law_file_is_ignored(tmp_path: Path) -> None:
    p = make_project(tmp_path / "p", {"laws/a.py": law("AOkLaw")})
    os.mkfifo(p / "laws" / "x.py")
    r = lexlegis(p, timeout=60)
    assert r.code == 0, r.out + r.err


def test_two_files_with_one_dotted_module_name_both_run(tmp_path: Path) -> None:
    p = make_project(
        tmp_path / "p",
        {"laws/a.b/x.py": law("OneLaw"), "laws/a/b/x.py": law("TwoLaw")},
    )
    r = lexlegis(p)
    assert r.code == 0, r.out + r.err
    assert names(r.out) == ["one", "two"]


def test_a_conftest_skip_on_a_law_is_a_cause_not_an_internal_error(tmp_path: Path) -> None:
    conftest = (
        "import pytest\n"
        "def pytest_collection_modifyitems(items):\n"
        "    for i in items: i.add_marker(pytest.mark.skip(reason='no'))\n"
    )
    p = make_project(tmp_path / "p", {"laws/a.py": law("AOkLaw"), "conftest.py": conftest})
    r = lexlegis(p)
    assert r.code == 2
    assert "INTERNALERROR" not in r.out + r.err
    assert "never started" in r.err


def test_a_law_class_defined_twice_in_a_block_is_exit_2(tmp_path: Path) -> None:
    again = law("AgainLaw")
    for i, wrap in enumerate(("if True:\n", "try:\n")):
        body = "".join("    " + ln + "\n" for ln in again.splitlines())
        tail = "except ImportError:\n    pass\n" if wrap == "try:\n" else ""
        p = make_project(tmp_path / f"p{i}", {"laws/a.py": again + "\n" + wrap + body + tail})
        r = lexlegis(p)
        assert r.code == 2, r.out + r.err
        assert "defined twice" in r.err


# (template, depth of {body}). The class is defined once at the top and once in the template.
BLOCKS = {
    "if": ("if True:\n{body}", 4),
    "elif": ("if False:\n    pass\nelif True:\n{body}", 4),
    "else": ("if False:\n    pass\nelse:\n{body}", 4),
    "try": ("try:\n{body}except ImportError:\n    pass\n", 4),
    "try-else": ("try:\n    pass\nexcept ImportError:\n    pass\nelse:\n{body}", 4),
    "except": ("try:\n    raise ValueError\nexcept ValueError:\n{body}", 4),
    "except*": ("try:\n    raise ValueError\nexcept* ValueError:\n{body}", 4),
    "finally": ("try:\n    pass\nfinally:\n{body}", 4),
    "with": ("with open(os.devnull):\n{body}", 4),
    "for": ("for _ in [0]:\n{body}", 4),
    "while": ("while True:\n{body}    break\n", 4),
    "match": ("match 1:\n    case 1:\n{body}", 8),
}


def indent(source: str, n: int) -> str:
    return "".join(" " * n + ln + "\n" for ln in source.splitlines())


@pytest.mark.parametrize("kind", sorted(BLOCKS))
def test_a_law_class_defined_twice_in_each_kind_of_block_is_exit_2(
    kind: str, tmp_path: Path
) -> None:
    again = law("AgainLaw")
    template, depth = BLOCKS[kind]
    source = again + "\n" + template.format(body=indent(again, depth))
    r = lexlegis(make_project(tmp_path / "p", {"laws/a.py": source}))
    assert r.code == 2, r.out + r.err
    assert "defined twice" in r.err


@pytest.mark.parametrize("keyword", ["def", "async def"])
def test_a_class_inside_a_function_is_not_a_second_definition(keyword: str, tmp_path: Path) -> None:
    again = law("AgainLaw")
    source = again + f"\n{keyword} f():\n" + indent(again, 4)
    r = lexlegis(make_project(tmp_path / "p", {"laws/a.py": source}))
    assert r.code == 0, r.out + r.err


def test_a_law_class_in_both_branches_of_one_if_is_exit_2_the_documented_shortcut(
    tmp_path: Path,
) -> None:
    one, other = indent(law("AgainLaw"), 4), indent(law("AgainLaw", ok="True"), 4)
    source = "import sys\nif sys.version_info > (3,):\n" + one + "else:\n" + other
    r = lexlegis(make_project(tmp_path / "p", {"laws/a.py": source}))
    assert r.code == 2, r.out + r.err
    assert "defined twice" in r.err
    assert "only one" in (Path(__file__).parents[2] / "doc/guide/limits.md").read_text()


def test_a_syntax_error_file_is_exit_2_as_before(tmp_path: Path) -> None:
    p = make_project(tmp_path / "p", {"laws/a.py": "class (:\n", "laws/b.py": law("GoodLaw")})
    assert lexlegis(p).code == 2


def test_the_law_option_does_not_hide_a_collection_error_in_another_file(tmp_path: Path) -> None:
    # The spec is silent. The TypeScript command also gives 2: a file that fails to load is a cause.
    p = make_project(
        tmp_path / "p", {"laws/a.py": law("GoodLaw"), "laws/b.py": "raise RuntimeError('boom')\n"}
    )
    r = lexlegis(p, "--law=good")
    assert r.code == 2, r.out + r.err
    assert "boom" in r.err
