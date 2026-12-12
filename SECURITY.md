# Security Policy

## Supported versions

The latest release on `main` receives fixes. Older tags are not maintained.

## Reporting a vulnerability

Report privately via GitHub Security Advisories:
<https://github.com/zahT3/dydl/security/advisories/new>

Please include: affected version, reproduction steps, impact, and any suggested fix.
Expect an initial response within 7 days.

Do not open a public issue for anything that can be exploited.

## Scope

This tool downloads publicly accessible media through third-party resolvers. Reports of interest:

- arbitrary code execution or command injection through a crafted link, resolver response, or
  filename (for example a filename that escapes the output directory),
- writing outside the requested output directory,
- credential or token leakage,
- a dependency with a known vulnerability.

Out of scope: Douyin's own anti-scraping measures, resolver availability or rate limits, and
copyright questions about downloaded content.
