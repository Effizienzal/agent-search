# Contributing to agent-search

Thanks for your interest in improving agent-search!

## Ways to contribute

- **Report a bug** — open an issue with steps to reproduce.
- **Suggest a feature** — open an issue describing the use case.
- **Send a pull request** — for fixes and features (see below).

## Development setup

```sh
git clone https://github.com/Effizienzal/agent-search
cd agent-search
git config core.hooksPath .githooks
blood pkg fetch
blood build agent_search.main -o ./agent-search
```

Run the tests before submitting:

```sh
blood pkg fetch && blood check && blood test && blood lint
sh tools/verify.sh
sh tools/compat_smoke.sh
```

## Pull requests

1. Fork and branch off `main`.
2. Keep changes focused; one logical change per PR.
3. Add or update tests for behaviour changes.
4. Ensure the test suite passes and the diff is clean.
5. Describe the *why* in the PR body, not just the *what*.

## Commit attribution

Commits are authored by the human maintainer; agent-made commits also carry a
`Co-authored-by: <agent/model>` trailer (added by `.githooks/prepare-commit-msg`
after the setup step above), so GitHub shows e.g. “Effizienzal and Muse Ember”
or “… and Claude” instead of attributing agent work to the human alone.
Agents should set `AGENT_AUTHOR_NAME` to their own model name when committing
(`AGENT_AUTHOR_NAME="Muse Ember" git commit ...`); otherwise the hook falls
back to the harness (`Claude`, `OpenCode`, `Codex`, …) from the environment,
and adds nothing for plain human commits. Author `user.email` should be the
GitHub-linked noreply address — an unlinked local email (as in old
`@Mac.lan` commits, mapped in `.mailmap`) makes GitHub show duplicate,
avatar-less copies of the same name.

For a linked avatar on non-Claude agents, create one free GitHub *machine
account* (a human-created automation account, permitted by GitHub's terms)
and point the hook at its noreply email. No token or password for it is
needed — it never pushes; it only links co-author trailers by email:

```sh
git config --global agent.botCoauthorEmail "<id>+<username>@users.noreply.github.com"
```

Use `--global` to cover every repo on the device, or omit it for this repo
only. Claude keeps its own `noreply@anthropic.com` trailer, which links
github.com/claude.

## Licensing of contributions

Unless you state otherwise in writing, contributions intentionally submitted for
inclusion are accepted under the project's [MIT](LICENSE) terms.

By contributing, you certify that you have the right to submit the work and that
it does not include code copied from unlicensed, source-available,
non-commercial, GPL, AGPL, LGPL, or otherwise incompatible sources.

AI-assisted contributions are allowed, but generated output must be reviewed as
source code, not pasted blindly. Do not submit generated code that matches public
code unless that public code has a compatible license and the required notices
are preserved. When a contribution is substantially AI-assisted, mention the tool
and the human review performed in the PR description.

## Code of conduct

This project follows the [Code of Conduct](CODE_OF_CONDUCT.md). By
participating, you are expected to uphold it.
