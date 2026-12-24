# Release notes: lexlegis 0.1.1 (pre-release)

A patch release. It changes one error message and adds one guide. No behaviour, exit code, report or seed output changes. Requirements and limits are the same as in [0.1.0](release-notes-0.1.0.md).

## What changed

- A law class that is still abstract (it lacks `given`, `actions` or `check`) gives exit code 2, as before. The message now also says that a shared base must not subclass `Law`, and how to write it as a mixin.
- New guide [writing laws](guide/writing-laws.md): how to import helper files from `laws/`, how to share a base, how to vary the setup, and what `check` sees before the first action.

## Install

The package is not on PyPI. Install the wheel from the GitHub release, or a copy of this repository with `pip install .`.
