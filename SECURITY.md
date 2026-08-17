# Security Policy

## Supported versions

Argus is currently pre-alpha and has no supported release line. Security fixes are applied
to the latest commit on the `main` branch until the first public release policy is defined.

## Reporting a vulnerability

Do not report vulnerabilities in public issues, discussions, or pull requests.

Use GitHub's private vulnerability reporting for this repository:

1. Open the repository's **Security** tab.
2. Select **Advisories**.
3. Select **Report a vulnerability**.

Include affected versions or commits, reproduction steps, impact, and any suggested
mitigation. Please avoid accessing other people's data, disrupting provider endpoints, or
publishing details before a fix is available.

If private vulnerability reporting is not enabled yet, contact the repository owner through
their GitHub profile and ask for a private reporting channel without including exploit
details in the initial public message.

## Security model

Argus will execute model-directed development tools against Git repositories. Until a public
alpha release explicitly says otherwise, use it only with repositories and provider accounts
you can safely expose to experimental software. The intended safeguards—including scoped
tools, Resource Leases, Diff Guard, worktree isolation, and Integration Gates—are described
in [PLAN.md](PLAN.md), but are not all implemented yet.
