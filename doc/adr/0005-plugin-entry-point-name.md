# ADR: Name of the pytest plugin entry point

## Status

ACCEPTED (2026-12-22)

## RACI

| Who | Role | RACI |
| --- | --- | --- |
| Project owner | Author and sole engineer | R, A |

## Context

[ADR 0004](0004-command-pytest-discovery-and-exit-codes.md) loads the plugin in the child process with `-p lexlegis.pytest_plugin`, with plugin autoload off. A developer who runs plain `pytest` gets the plugin through the `pytest11` entry point.

The PRD named the entry point `lexlegis`. In the build on 2026-12-22, a run with autoload on and `-p lexlegis.pytest_plugin` failed with `ValueError: Plugin already registered under a different name: lexlegis=<module 'lexlegis.pytest_plugin'>`. pytest registers one module under one name.

## Decision

The entry point is named like its module: `[project.entry-points.pytest11] "lexlegis.pytest_plugin" = "lexlegis.pytest_plugin"`. Then `-p lexlegis.pytest_plugin` and the entry point are the same registration, and the plugin loads once whichever way it is requested.

## Consequences

- A developer disables the plugin with `-p no:lexlegis.pytest_plugin`, not `-p no:lexlegis`. The command guide says so.
- A change of the entry point name needs a new ADR.
