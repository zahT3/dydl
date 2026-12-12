## What changed

<!-- One paragraph. Link the issue if there is one: Closes #123 -->

## Why

<!-- The failure or limitation this addresses. For resolver changes include a --dry-run sample. -->

## Checklist

- [ ] `make test` is green (24+ tests)
- [ ] stdout still prints only the final path; exit codes unchanged (0/1/2/3)
- [ ] New user-facing strings exist in both `en` and `zh` in `src/dydl/i18n.py`
- [ ] `README.md` and `README.zh-CN.md` updated together (and `make docs-check` passes)
- [ ] No secrets, tokens, or private video ids in the diff
- [ ] Real download verified locally when download/validation logic changed (paste the ffprobe line)
