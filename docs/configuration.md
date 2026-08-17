# M1 configuration and onboarding

Argus keeps configuration at three trust levels:

- `.argus/project.yaml` and `.argus/team.yaml` belong to a Git Repository and may be
  committed;
- `providers.yaml` belongs to the user and defaults to
  `~/.config/argus/providers.yaml`;
- the Project registry defaults to `~/.local/state/argus/argus.db`.

`ARGUS_CONFIG_DIR` and `ARGUS_STATE_DIR` override the two user directories. Provider
credentials are never written to any of these files. A ProviderProfile stores only an
environment variable name such as `OPENAI_API_KEY`.

## Onboarding

Run interactive onboarding in a Git Repository:

```console
argus init .
argus doctor
argus demo
```

The wizard can create or reuse a user-level ProviderProfile, choose a model, and select
the Lead Agent and ReleasePolicy approver. It detects a conservative language label and
default check command from common project markers.

For CI and scripts, use the non-interactive default preset:

```console
argus init . --preset default --yes
```

An existing ProviderProfile can be reused across isolated Projects:

```console
argus provider add shared \
  --base-url https://api.openai.com/v1 \
  --api-key-env OPENAI_API_KEY \
  --model gpt-5

argus init ../project-a --preset default --yes --provider shared
argus init ../project-b --preset default --yes --provider shared
argus project list
```

Connection and capability testing with `argus provider test` belongs to M2. M1 validates
the local profile, model references, and separation from Project configuration.

## Custom roles and agents

Role instructions are read from a UTF-8 prompt file and embedded in the declarative Team
configuration:

```console
argus role create custom:security@1 \
  --description "Reviews security-sensitive changes" \
  --instructions-file prompts/security.md \
  --task-type security_review \
  --allowed-tool read

argus agent add security custom:security@1 \
  --provider shared \
  --model gpt-5

argus agent configure security --lead --release-approver
argus team validate
```

Lead Agent selection is a single `lead_agent` reference, so a successful update always
leaves exactly one Lead Agent. ReleasePolicy changes are validated and atomically replace
the Team YAML:

```console
argus team configure-release \
  --approver security \
  --fallback architect \
  --fallback-after 1800
```

The fallback only delegates the right to issue a new decision; it does not release any
resource by itself.

## Explicit migrations

Configuration schemas never upgrade during `init`, `doctor`, or Team resolution. To
upgrade a Selected Project from the previous Project schema:

```console
argus config migrate
```

Pass a Repository path to migrate a Project that is not selected:

```console
argus config migrate ../project-a
```

The current migration upgrades Project schema 1 to schema 2, adding explicit `language`
and `checks` fields. It validates the Project and referenced Team before atomically
replacing `project.yaml`; unknown schema versions are rejected.
