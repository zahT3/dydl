# Contributing

Thanks for helping. This repository is small on purpose — keep changes focused.

## Quick start

```bash
git clone https://github.com/zahT3/dydl && cd dydl
make dev          # .venv + editable install
make test         # 34 offline unit tests
make lint         # syntax check
```

Network-dependent behaviour (resolvers, CDN downloads) cannot be unit-tested reliably. For
changes to resolvers or ranking, include a `--dry-run` transcript in the pull request and, when
possible, one real download result showing the final `ffprobe` line.

## Ground rules

- **stdout is a contract.** On success it prints only the final absolute path (or `--json`
  metadata). Everything else goes to stderr.
- **Exit codes are a contract.** `0` success, `1` resolve failure, `2` download failure,
  `3` bad arguments.
- **Never trust a single resolver field.** The CDN URL's `br=` parameter is the only reliable
  bitrate signal we have found; `bit_rate` from resolvers is sometimes `size`.
- **Always validate downloads.** `ffprobe` must report a video stream with duration > 0 before a
  file is accepted.
- **No new runtime dependencies** unless there is no way around it. `requests` is the only one.

## Adding a resolver

1. Write a `parse_<name>(data: dict) -> dict` function in `src/dydl/cli.py` returning the
   normalised shape (`item_id`, `author`, `title`, `desc`, `duration`, `cover`, `music`, `type`,
   `images`, `candidates`, `statistics`). Candidates must be built with `cand(...)`.
2. Append `("<name>", "<url template with {q}>", parse_<name>)` to `PARSERS`. Order matters:
   earlier entries are tried first.
3. Add a fixture-based unit test in `tests/test_dydl.py` using a trimmed real response.
4. Confirm `make test` is green and include one `--dry-run` sample in the PR.

## Code style

- English comments and docstrings; user-facing strings go through `i18n.t()` and must exist in
  both `en` and `zh`.
- Python 3.9+ compatible (`from __future__ import annotations` at module top).
- Keep functions small and side effects explicit (network vs. disk vs. printing).

## Commits and pull requests

- [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `docs:`, `ci:`,
  `refactor:`, `test:`, `chore:`).
- One logical change per commit; one topic per pull request.
- PR checklist: tests green, exit codes and stdout unchanged, docs updated (`README.md` and
  `README.zh-CN.md` stay in sync), no secrets or tokens in the diff.

## Reporting bugs

Use the issue form. Include the exact command, the full stderr, the exit code, `dydl --version`,
OS, Python version, and whether `ffprobe` is installed. If the link is private, replace the ID
with a public sample link that reproduces the problem.
