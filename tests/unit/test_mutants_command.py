"""Tests that kill mutants of the command (found by scripts/mutate.sh). Fakes, no real process."""

import dataclasses
from pathlib import Path

import pytest
from memfs import DIR, FakeChild, Out, World

from lexlegis.cli import command
from lexlegis.cli.command import run_command
from lexlegis.encode import json_text
from lexlegis.report import Report
from lexlegis.reportdir import make_record

CWD = Path("/proj")


def put(w: World, name: str, state: str, report: Report | None = None) -> None:
    rec = make_record(state, name, f"/proj/laws/{name}.py", report=report)
    w.files[DIR / f"{name}.json"] = json_text(rec).encode()


def run(w: World, argv: list[str], system: object = None) -> tuple[int, Out, Out]:
    out, err = Out(), Out()
    code = run_command(argv, {}, out, err, CWD, system or w.system())  # type: ignore[arg-type]
    return code, out, err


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


def test_a_usage_error_prints_the_message_then_the_usage() -> None:
    code, out, err = run(World(), ["--nope"])
    assert code == 2
    assert out.text == ""
    assert err.text == (
        "lexlegis: unknown or malformed argument '--nope'\n"
        "usage: lexlegis [--json=<file>] [--law=<name>]\n"
    )


def test_a_second_signal_says_so_in_exact_words() -> None:
    w = World()
    hang(w, ignores_term=True)
    signal_at(w, [1.0, 2.0])
    _, _, err = run(w, [])
    assert err.text == "lexlegis: the command was interrupted again and stopped without a report\n"


def test_a_second_signal_exactly_500_milliseconds_later_is_a_second_signal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(command, "POLL", 0.5)  # exact steps of the fake clock
    w = World()
    hang(w, ignores_term=True)
    signal_at(w, [1.0, 1.5])
    _, _, err = run(w, [])
    assert "again" in err.text


def test_the_kill_comes_exactly_5_seconds_after_the_term(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(command, "POLL", 1.0)
    w = World()
    hang(w, ignores_term=True)
    signal_at(w, [1.0])
    run(w, [])
    assert w.child is not None
    calls = dict(w.child.calls)
    assert calls["kill"] - calls["terminate"] == 5.0


def test_the_law_option_reaches_the_decision() -> None:
    w = World()
    put(w, "a", "passed", Report("a", "passed", 1, 1))
    code, _, err = run(w, ["--law=zz"])
    assert code == 2
    assert "--law=zz matches no law. Known laws: a" in err.text


def test_the_json_file_is_written_beside_the_target_with_the_token() -> None:
    w = World()
    w.on_start = lambda env: put(w, "a", "passed", Report("a", "passed", 1, 1))
    system = w.system()
    write = system.files.write
    seen: list[Path] = []

    def spy(p: Path, data: bytes) -> None:
        seen.append(p)
        write(p, data)

    files = dataclasses.replace(system.files, write=spy)
    system = dataclasses.replace(
        system, files=files, json=dataclasses.replace(system.json, files=files)
    )
    code, _, _ = run(w, ["--json=out.json"], system)
    assert code == 0
    assert CWD / ".out.json.t0.tmp" in seen
