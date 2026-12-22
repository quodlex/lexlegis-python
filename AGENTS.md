# AGENTS.md

## Project overview

lexlegis-python is the Python library for lexlegis. A developer writes laws (rules that must always hold), and the package searches for a sequence of calls that breaks them. It runs laws under pytest and ships a `lexlegis` command.

It follows the specification in `github.com/quodlex/lexlegis-spec`: [`doc/spec/lexlegis.md`](https://github.com/quodlex/lexlegis-spec/blob/main/doc/spec/lexlegis.md). Decisions for every language are in the [specification ADRs](https://github.com/quodlex/lexlegis-spec/tree/main/doc/adr/). Decisions for Python only are in [`doc/adr/`](doc/adr/). The sibling libraries (`lexlegis-typescript`, `lexlegis-go`, `lexlegis-php`) made many of the same decisions: read their ADRs before you decide something new.

See [`doc/documentation_index.md`](doc/documentation_index.md) for all documents.

## Mandatory reading

Before you write or change code, read [`doc/rules/architecture.md`](doc/rules/architecture.md) and [`doc/rules/testing.md`](doc/rules/testing.md) in full.

## Way of working

1. Write the PRD in `doc/specs/spec-<name>.md`.
2. Build one phase at a time.
3. Add each new document to the documentation index.
