# PRD: Hardening and release (phases 4 and 5)

Status: Draft · Last updated: 2026-12-22

## Problem

The engine, the plugin and the command work and pass their tests. Three things are still unproven: that the tests catch real faults (no mutation run yet), that an installed package works outside this repo, and that a user can adopt the library (no README, no law protection guide, no release notes). Four small gaps from review remain.

## Rules that bind every unit

- The shared specification is never changed, extended or reinterpreted. A requirement the package cannot meet goes to the project owner in the final report. Only a case the "Language limits" section already allows may differ, with an ADR.
- Run Python and every tool only through `scripts/py.sh` or another Docker command with `--cpus` and `--memory` caps. Never on the host.
- Not a git repository: no `git commit`.
- Tests first. A new check is red before the code that makes it green.
- No publish to PyPI. The version stays `0.0.0` until the owner decides. No licence text is chosen by the agent: the owner decides it.

## Stories

**HR-1 Law protection.** As a team lead, I want a guide for GitHub that makes a change to `laws/` need approval by another person, so that nobody weakens a law alone. The guide follows the specification section "Protection of laws" and the sibling guide in `lexlegis-typescript/doc/guide/law-protection.md`, with the Python files to protect (`laws/`, `conftest.py` in it, `pyproject.toml` pytest settings, `lexlegis` invocation in CI).
- Done when: the guide exists, is in the index, lists each protected file with the reason, shows a CODEOWNERS and a branch rule setup, and a test checks that each file and command the guide names exists in the sample project.

**HR-2 Mutation testing.** As a maintainer, I want a capped container run of `mutmut` over `src/lexlegis`, so that a weak test shows up.
- `scripts/mutate.sh` runs in Docker with `--cpus` and `--memory --memory-swap` caps (default 4 and 16g, override by `MUTATE_CPUS` and `MUTATE_MEM`) and a per-run timeout.
- Done when: every surviving mutant in the core modules (`seed`, `rng`, `gen`, `draw`, `engine`, `shrink`, `execute`, `thrown`, `name`, `validate`, `encode`, `render`, `report`, `records`, `reportdir`, `cli/decide`, `cli/args`) is either killed by a new test or listed with a reason it is equivalent. Code that cannot be mutated usefully is listed with the reason. The score before and after is recorded.

**HR-3 Language limits audit.** As the project owner, I want each item of the specification section "Language limits" checked against the package, so that no undocumented difference exists.
- Done when: an audit has one row per limit item and per spec requirement that the package handles in a Python specific way, with the evidence (file, test) and a verdict. `doc/guide/limits.md` matches. Any verdict "cannot meet" is not fixed by changing the spec: it goes to the owner list.

**HR-4 Review gaps.**
- A law class defined twice in one file is found also inside `if`, `try` or other blocks at module level (an AST walk, not only top-level statements). An unparsable file keeps today's behaviour.
- A test runs the shell commands that each guide shows in a fenced block marked ```` ```console ```` or ```` ```sh ```` against a sample project in a temp dir, or the guide marks a block as "not run" with a reason.
- An `after_run` failure after a `propagate` or `KeyboardInterrupt` exception: read the specification and the TypeScript library, then do what they do. If they differ or the spec is silent, report to the owner and keep today's behaviour.
- `--law=X` with a collection error in another law file: read the TypeScript command and the specification. If the spec is silent and TypeScript differs from us, report to the owner. Do not change behaviour without the spec saying so.

**HR-5 Packaging.** As a user, I want `pip install lexlegis` to work in a clean environment.
- Done when, on 3.11, 3.12 and 3.13: the sdist and the wheel build (hatchling, in Docker); `twine check` passes; the wheel holds `py.typed` and no tests; a clean venv with only the wheel runs a sample project with a passing, a failing and a broken law through the `lexlegis` command with exit codes 0, 1 and 2, and through plain `pytest` (plugin autoload); `lexlegis --json` output equals the sample expected file; `pip install` leaves no extra runtime dependency but pytest.
- A `tests/packaging/` suite and a script `scripts/check-package.sh` do this. The CI file gets a job that runs it, and a job for a sample project.

**HR-6 Documents.** README (what it is, install, a law of about 20 lines, run, exit codes, report, limits, link to the specification, status "not published"), `doc/release-notes-0.1.0.md` (draft, in the style of the TypeScript notes: what it does, requirements, things to know, install), `CHANGELOG.md`, the documentation index.
- Done when: every claim in README and notes is checked against the code or a test by a reviewer, and the README example runs in a test.

## Out of scope

Publishing, choosing a licence, Windows and macOS, xdist, async actions, other pytest majors.

## Owner list (to report, not to decide)

Licence. PyPI name claim and publish. Any "cannot meet" verdict. The behaviour of the two review gaps where the spec is silent.
