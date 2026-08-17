# Contributing to Argus

Thank you for helping build Argus. The project is pre-alpha, so discussing a substantial
change before implementing it will usually save time.

## Before you start

- Read the [development plan](PLAN.md), [domain language](CONTEXT.md), and relevant
  [architecture decisions](docs/adr/).
- Search existing issues before opening a new one.
- For a substantial feature or architecture change, open an issue describing the use case,
  invariants, and alternatives first.
- Keep user-visible terminology consistent with `CONTEXT.md`.

## Development setup

Install Python 3.12+ and [uv](https://docs.astral.sh/uv/), then run:

```console
git clone https://github.com/Khalwaia/Argus.git
cd Argus
uv sync --all-groups
uv run argus --help
```

Run the same checks used by CI before submitting a pull request:

```console
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest --cov=argus --cov-report=term-missing
uv run pip-audit
```

To apply safe automatic formatting and lint fixes:

```console
uv run ruff format .
uv run ruff check --fix .
```

## Changes and tests

- Add tests for new behavior and regressions.
- Test through a module's public interface where possible.
- Keep model output untrusted: parse it into typed proposals and validate state changes in
  deterministic code.
- Never write provider secrets, prompts containing secrets, runtime databases, or agent
  worktrees into a Project repository.
- Update the domain language or add an ADR when a change introduces a durable new concept or
  reverses an accepted architectural decision.

## Pull requests

Keep each pull request focused. Include:

- the problem and intended outcome;
- the design or implementation approach;
- tests performed;
- user-facing or security implications;
- documentation or ADR changes, when relevant.

By submitting a contribution, you agree that it is licensed under the Apache License 2.0.
All contributors must follow the [Code of Conduct](CODE_OF_CONDUCT.md).
