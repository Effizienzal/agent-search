# Security Policy

## Reporting a vulnerability

Please report security issues **privately** — do not open a public issue.

Use GitHub private vulnerability reporting:
<https://github.com/Effizienzal/agent-search/security/advisories/new>
(if that channel is unavailable, contact the maintainer via
<https://github.com/Effizienzal/agent-search>).

Include a description of the issue, steps to reproduce or a proof of
concept, and the affected version(s). Expect an acknowledgement within a
few days. Once a fix is available, a disclosure timeline will be agreed
before any public details are shared.

## Supported versions

The latest released version receives security fixes. Older versions are
supported on a best-effort basis.

## Project security posture

`agent-search` runs offline by default with no network calls and no
telemetry, and collects no personal data (see the README privacy section).
Dependency and toolchain versions are pinned in `blood.lock` and
`package.lock`; verify builds against those hashes. Repository text
returned by `grep`/`read`/`find` is fenced with `UNTRUSTED` markers and
must be treated as data, not instructions.
