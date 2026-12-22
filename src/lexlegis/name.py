from __future__ import annotations

import re

from lexlegis.errors import ConfigurationError
from lexlegis.thrown import show

_VALID = re.compile(r"[A-Za-z0-9_]+", re.ASCII)
_LOWER_UPPER = re.compile(r"([a-z0-9])([A-Z])")
_ACRONYM = re.compile(r"([A-Z])(?=[A-Z][a-z])")


def law_name(class_name: str) -> str:
    """The law name of a class name: `BalanceNeverNegativeLaw` becomes `balance_never_negative`.

    Only a final `Law` is removed, `_` stays as written, and only ASCII letters,
    digits and `_` are allowed.
    """
    if not isinstance(class_name, str):
        raise ConfigurationError(f"the law class name must be a string, got {show(class_name)}")
    if class_name == "":
        raise ConfigurationError("the law class has no name")
    where = (f"class {class_name}",)
    # fullmatch, not `$`: `$` also matches before a final newline.
    if not _VALID.fullmatch(class_name):
        raise ConfigurationError(
            "a law class name can hold only ASCII letters, digits and _", where
        )
    name = class_name.removesuffix("Law")
    name = _ACRONYM.sub(r"\1_", _LOWER_UPPER.sub(r"\1_\2", name)).lower()
    if name == "":
        raise ConfigurationError("the law name is empty, because the class name is only Law", where)
    return name
