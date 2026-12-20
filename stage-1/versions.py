"""Version parsing and range membership (spec section 3). Pure functions."""
import re

_VER = re.compile(r"(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})")


def parse(text):
    """Return (major, minor, patch) or None when text is not a valid version."""
    if not isinstance(text, str):
        return None
    m = _VER.fullmatch(text)
    return tuple(int(g) for g in m.groups()) if m else None


def key(text):
    return parse(text)


def in_range(version, rng):
    """version: tuple; rng: {"introduced": str|None, "fixed": str|None}."""
    lo, hi = rng["introduced"], rng["fixed"]
    if lo is not None and version < parse(lo):
        return False
    if hi is not None and version >= parse(hi):
        return False
    return True


def in_any(version, ranges):
    return any(in_range(version, r) for r in ranges)
