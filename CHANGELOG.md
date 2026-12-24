# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). The versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.1] - 2026-12-24

- A law class that is still abstract now gets an error that says a shared base must be a plain mixin class, listed before `Law`. The behaviour and the exit code (2) are unchanged.
- New guide `doc/guide/writing-laws.md`: helper files in `laws/` (import them as `laws._name`), shared bases, varying the setup with a first action, and what `check` sees first.

## [0.1.0] - 2026-12-22

This is version 0.1.0, a pre-release. It follows version 0.1 of the specification, which is a draft. A later change of the draws or of the shrinking passes changes what a seed gives.

- New command `lexlegis`. It finds the law files under `laws/`, runs them under pytest in a child process and exits with 0 when each law passed, 1 when a law failed and 2 when laws did not run. Each cause of exit code 2 is named on standard error.
- New text report with a replay line, and `--json=<file>` for the JSON report of the specification. `--law=<name>` runs one law.
- `LEXLEGIS_SEED` fixes the seed. Any value that is not a whole number from 0 to 9223372036854775807 is a configuration error.
- New pytest plugin (`pytest11` entry point `lexlegis.pytest_plugin`). Plain `pytest` runs laws too, without the guarantees of the command.
- New engine: seeded random source, generators (`Gen`), actions, rejections, vacuous-law detection, a repeat of each failure and shrinking.
- `before_run` and `after_run` reset state between runs. A failing hook stops the search.
- New guides: `doc/guide/command.md`, `report.md`, `reset.md`, `limits.md` and `law-protection.md`, with example files in `doc/guide/protection/`.
- New `README.md` whose example runs in a test through the real command.
