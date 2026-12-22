from __future__ import annotations

MAX_CAUSE_DEPTH = 100
UNREADABLE = "<unreadable>"
UNSHOWN = "(value cannot be shown)"
_SHOW_LIMIT = 80


def error_type(exc: BaseException) -> tuple[str, ...]:
    """The error type of ADR 0002: `module.qualname` of `exc` and of each `__cause__`, at most 100.

    The walk stops at a cycle. A read that raises adds `<unreadable>` and stops it. Never raises.
    """
    names: list[str] = []
    seen: list[object] = []
    cur: object = exc
    while len(names) < MAX_CAUSE_DEPTH:
        # `is`, not a set: ADR 0002 forbids hash() and id(), and a cycle needs only identity.
        if any(cur is s for s in seen):
            break
        seen.append(cur)
        try:
            cls = type(cur)
            names.append(f"{cls.__module__}.{cls.__qualname__}")
            cur = getattr(cur, "__cause__", None)
        except Exception:
            names.append(UNREADABLE)
            break
        if cur is None:
            break
    return tuple(names)


def describe_thrown(v: object) -> str:
    """`ClassName: text` for a thrown value, or `ClassName: (value cannot be shown)`."""
    name = type(v).__qualname__
    try:
        return f"{name}: {v}"
    except Exception:
        return f"{name}: {UNSHOWN}"


def show(v: object) -> str:
    """A short text of a wrong value for a configuration error message. Never raises."""
    try:
        if isinstance(v, str):
            text = repr(v)
            return text if len(text) <= _SHOW_LIMIT else text[:_SHOW_LIMIT] + "..."
        if isinstance(v, (bool, int, float)) or v is None:
            return repr(v)
        if callable(v):
            return "a function"
        return f"a {type(v).__qualname__}"
    except Exception:
        return "a value"
