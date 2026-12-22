"""The exit code of the command (CM-6). Pure: it sees the end state of the child and the records."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from lexlegis.report import Report
from lexlegis.reportdir import BadRecord, Record


@dataclass(frozen=True, slots=True)
class Decision:
    code: int
    # Raw text of laws, the application and the child: the writer escapes it.
    causes: list[str]
    # The reports of the selected laws that passed or failed: the JSON file holds these.
    laws: list[Report]
    # `laws` and the failures that a law kept before its hook failed: the text report holds these.
    shown: list[Report]


def _unique(items: Sequence[str]) -> list[str]:
    out: list[str] = []
    for i in items:
        if i not in out:
            out.append(i)
    return out


def _child_causes(code: int | None, failed: bool, explained: bool) -> list[str]:
    if code is None:
        return ["the test process did not end"]
    if code < 0:
        return [f"the test process ended by signal {-code}, so it did not finish its report"]
    if code not in (0, 1):
        return [f"pytest ended with code {code}, which is not a result of the laws"]
    if code == 1 and not explained:
        return ["pytest reported a failure that no failed law record explains"]
    if code == 0 and failed:
        return ["pytest reported success, but a law failed"]
    return []


def _record_cause(r: Record, interrupted: bool) -> str | None:
    if r.state == "found" and not interrupted:
        return (
            f"law {r.name} was found in {r.file} but never started: "
            "it was skipped or deselected, or the test process ended"
        )
    if r.state == "started" and not interrupted:
        return f"law {r.name} did not finish: the test process ended before the law reported"
    if r.state == "did not run":
        return f"law {r.name} did not run: {r.cause}"
    if r.state == "collection error":
        return f"collection error in {r.name}: {r.cause}"
    return None


def decide(
    records: Sequence[Record | BadRecord],
    child_code: int | None,
    law: str | None,
    interrupted: bool,
) -> Decision:
    """`child_code` is None if the child did not end, and negative if a signal ended it."""
    causes: list[str] = []
    good: list[Record] = []
    for r in records:
        if isinstance(r, BadRecord):
            causes.append(f"the record {r.file} cannot be read: {r.why}")
        else:
            good.append(r)
    laws = [r for r in good if r.state != "collection error"]

    names: dict[str, list[Record]] = {}
    for r in laws:
        names.setdefault(r.name, []).append(r)
    duplicates = [n for n, same in names.items() if len(same) > 1]
    for n in duplicates:
        files = " and ".join(sorted(r.file for r in names[n]))
        causes.append(f"two laws are named {n}: {files}")

    for r in good:
        if r.state in ("found", "started") and r.name in duplicates:
            continue
        cause = _record_cause(r, interrupted)
        if cause is not None:
            causes.append(cause)

    selected = [r for r in laws if (r.name == law if law is not None else r.state != "filtered")]
    if not selected and not interrupted:
        if law is None:
            causes.append("no law exists under laws/")
        else:
            known = ", ".join(sorted({r.name for r in laws})) or "none"
            causes.append(f"--law={law} matches no law. Known laws: {known}")

    done = sorted(
        (r for r in selected if r.report is not None and r.name not in duplicates),
        key=lambda r: r.name,
    )
    reports = [r.report for r in done if r.report is not None]
    any_failed = any(r.state == "failed" for r in selected)
    if interrupted:
        causes.append("the command was interrupted")
    else:
        explained = any_failed or any(r.state in ("did not run", "collection error") for r in good)
        causes += _child_causes(child_code, any_failed, explained)

    kept = [r.earlier for r in selected if r.earlier is not None and r.name not in duplicates]
    shown = sorted([*reports, *kept], key=lambda r: r.name)
    code = 2 if causes else 1 if any_failed else 0
    return Decision(code, _unique(causes), reports, shown)
