#!/usr/bin/env python3
"""Verify README.md and README.zh-CN.md keep the same heading structure."""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent


def headings(path: pathlib.Path) -> list:
    return [
        re.sub(r"^#{1,3}\s+", "", ln).strip()
        for ln in path.read_text(encoding="utf-8").splitlines()
        if re.match(r"^#{1,3}\s+", ln)
    ]


def main() -> int:
    en = headings(ROOT / "README.md")
    zh = headings(ROOT / "README.zh-CN.md")
    ok = True
    if len(en) != len(zh):
        print(f"✗ heading count differs: README.md={len(en)} README.zh-CN.md={len(zh)}")
        ok = False
    for i, (a, b) in enumerate(zip(en, zh), 1):
        if (a == "") != (b == ""):
            print(f"✗ heading {i} mismatch: {a!r} vs {b!r}")
            ok = False
    if not ok:
        return 1
    print(f"✓ READMEs aligned: {len(en)} headings each")
    return 0


if __name__ == "__main__":
    sys.exit(main())
