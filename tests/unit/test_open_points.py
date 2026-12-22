import os

import pytest

from lexlegis import Gen
from lexlegis.encode import json_text
from lexlegis.errors import ConfigurationError
from lexlegis.reportdir import read_records


@pytest.mark.parametrize("c", ["\u202e", "\u2066", "\u200f", "\u061c"])
def test_json_escapes_bidirectional_controls(c: str) -> None:
    out = json_text(f"a{c}b")
    assert c not in out
    assert out == f'"a\\u{ord(c):04x}b"'


@pytest.mark.parametrize("empty", [[], ()])
def test_empty_fixed_choice_is_a_configuration_error(empty: list[object]) -> None:
    with pytest.raises(ConfigurationError):
        Gen.choice(empty)


def test_a_fifo_record_is_a_bad_record_and_does_not_hang(tmp_path) -> None:  # type: ignore[no-untyped-def]
    os.mkfifo(tmp_path / "x.json")
    (rec,) = read_records(tmp_path)
    assert type(rec).__name__ == "BadRecord"


def test_a_symlink_record_is_a_bad_record(tmp_path) -> None:  # type: ignore[no-untyped-def]
    (tmp_path / "t").write_text("{}")
    os.symlink(tmp_path / "t", tmp_path / "x.json")
    (rec,) = read_records(tmp_path)
    assert type(rec).__name__ == "BadRecord"
