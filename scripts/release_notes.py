#!/usr/bin/env python3
"""Print one version's CHANGELOG.md section, used as the GitHub release notes."""

import argparse
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version")
    parser.add_argument("--changelog", default=os.path.join(ROOT, "CHANGELOG.md"))
    args = parser.parse_args()
    with open(args.changelog, encoding="utf-8") as handle:
        text = handle.read()
    match = re.search(rf"^## \[{re.escape(args.version)}\][^\n]*\n(.*?)(?=^## \[|\Z)",
                      text, re.MULTILINE | re.DOTALL)
    notes = match.group(1).strip() if match else ""
    if not notes:
        print(f"no CHANGELOG entry for {args.version}", file=sys.stderr)
        return 1
    sys.stdout.reconfigure(encoding="utf-8")
    print(notes)
    return 0


if __name__ == "__main__":
    sys.exit(main())
