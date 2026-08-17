# Argus

[![CI](https://github.com/Khalwaia/Argus/actions/workflows/ci.yml/badge.svg)](https://github.com/Khalwaia/Argus/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.12%2B-blue.svg)](pyproject.toml)

Argus is an open-source, local-first orchestrator for teams of AI coding agents. It is
designed to let agents work in parallel while keeping every change isolated, reviewable,
and under deterministic control.

[Русская версия](README.ru.md)

> [!IMPORTANT]
> Argus is in pre-alpha development. The command-line foundation is usable, but agent
> execution is not implemented yet. Follow the [development plan](PLAN.md) for scope and
> progress.

## Why Argus

Many agent systems rely on prompts alone to coordinate concurrent edits. Argus instead
combines model decisions with deterministic safeguards:

- every Task runs on its own Git branch and worktree;
- Projects isolate teams, tasks, history, worktrees, locks, and budgets;
- file and directory write access is protected by persistent Resource Leases;
- a configurable AgentProfile, such as a Reviewer using a chosen model, issues typed
  ReleaseDecisions before locks can be released;
- an Integration Queue serializes changes to the shared branch;
- model output proposes actions, while trusted code validates and applies them.

## Configuration and onboarding

The default Team contains four configurable AgentProfiles: Architect, Coder, Tester, and
Reviewer. Exactly one Lead Agent is required. M1 supports declarative custom roles,
individual provider/model assignment, a configurable ReleasePolicy, isolated Project
registration, and explicit configuration migrations.

Run the interactive onboarding flow inside a Git Repository:

```console
argus init .
argus doctor
argus demo
```

For scripts and CI, use `argus init . --preset default --yes`. ProviderProfiles are stored
in user configuration and can be reused across Projects without putting credentials in a
Repository. See the [M1 configuration and migration guide](docs/configuration.md) for the
full CLI workflow.

Agent execution and provider connection testing begin in M2; `argus demo` is currently a
local configuration smoke test and does not call a model endpoint.

## Current quick start

Argus has not been published to PyPI yet. To run the development version from a checkout:

```console
git clone https://github.com/Khalwaia/Argus.git
cd Argus
uv sync --all-groups
uv run argus --help
uv run argus --version
uv run argus demo
```

Python 3.12+ and [uv](https://docs.astral.sh/uv/) are required for development.

## Architecture and roadmap

Argus starts as a Python CLI and modular monolith backed by SQLite and `asyncio`. Runtime
worktrees live in the user's Argus state directory rather than inside registered
repositories. The first modules with genuine adapter seams will be model providers, state
storage, and execution environments.

- [Development plan](PLAN.md)
- [Domain language](CONTEXT.md)
- [Architecture decisions](docs/adr/)

The delivery milestones are:

1. open-source foundation;
2. configuration, Projects, Teams, and onboarding;
3. providers and a single-Task vertical slice;
4. Resource Leases and safe parallelism;
5. review and integration gates;
6. execution hardening and public alpha.

## Contributing and security

Contributions are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) and the
[Code of Conduct](CODE_OF_CONDUCT.md) before opening a change. Report vulnerabilities as
described in [SECURITY.md](SECURITY.md), not in a public issue.

Argus is licensed under the [Apache License 2.0](LICENSE).
