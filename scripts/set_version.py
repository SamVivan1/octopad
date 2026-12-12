#!/usr/bin/env python3
"""Write the one product version into VERSION and firmware_version.h."""

import argparse
import os
import re
import sys

SEMVER = re.compile(r"\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?")
HEADER = '#define FIRMWARE_VERSION "{}"\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", nargs="?")
    parser.add_argument("--check", action="store_true", help="exit 2 if the files disagree")
    parser.add_argument("--root",
                        default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    args = parser.parse_args()
    version_path = os.path.join(args.root, "VERSION")
    header_path = os.path.join(args.root, "firmware_version.h")

    if args.check:
        with open(version_path, encoding="utf-8") as handle:
            version = handle.read().strip()
        with open(header_path, encoding="utf-8") as handle:
            return 0 if handle.read() == HEADER.format(version) else 2

    if not args.version or not SEMVER.fullmatch(args.version):
        parser.error("expected a version like 2.9.0")
    for path, text in ((version_path, args.version + "\n"),
                       (header_path, HEADER.format(args.version))):
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
