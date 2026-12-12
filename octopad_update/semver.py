"""The subset of Semantic Versioning 2.0 the update path needs."""

import re

_PATTERN = re.compile(
    r"(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
    r"(?:\+([0-9A-Za-z.-]+))?")


def _match(text: str):
    match = _PATTERN.fullmatch(text)
    if match is None:
        raise ValueError(f"not a version: {text!r}")
    return match


def parse(text: str):
    """``(major, minor, patch, prerelease_tuple)``."""
    major, minor, patch, pre, _build = _match(text).groups()
    return int(major), int(minor), int(patch), tuple(pre.split(".")) if pre else ()


def _key(text: str):
    *core, pre = parse(text)
    # Numeric identifiers sort numerically and below alphanumeric ones; a
    # release (no prerelease) sorts above any of its prereleases.
    ids = tuple((0, int(part), "") if part.isdigit() else (1, 0, part) for part in pre)
    return tuple(core), not pre, ids


def compare(a: str, b: str) -> int:
    left, right = _key(a), _key(b)
    return (left > right) - (left < right)


def is_newer(candidate: str, current: str) -> bool:
    return compare(candidate, current) > 0


def is_dev(text: str) -> bool:
    _major, _minor, _patch, pre, build = _match(text).groups()
    return (pre or "").startswith("0.dev") or build == "dev"
