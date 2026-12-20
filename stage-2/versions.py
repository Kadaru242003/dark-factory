"""Version parsing, order and range membership for the four ecosystems (stage 2 spec "Versions").

key(eco, text) returns a comparable tuple (equal tuples are the same version) or None when text
is not a version of that ecosystem. Keys of one ecosystem compare with <, ==, >. Pure functions.
"""
import re
from functools import lru_cache

ECOSYSTEMS = ("plain", "wren", "heron", "crane")
_NUM = r"(?:0|[1-9][0-9]{0,8})"
_PLAIN = re.compile(r"(%s)\.(%s)\.(%s)" % (_NUM, _NUM, _NUM))
_ID = r"[0-9A-Za-z-]+"
_WREN = re.compile(r"(%s)\.(%s)\.(%s)(?:-(%s(?:\.%s)*))?(?:\+(%s(?:\.%s)*))?" %
                   (_NUM, _NUM, _NUM, _ID, _ID, _ID, _ID))
_HERON = re.compile(r"(?:(%s)!)?(%s(?:\.%s){0,4})(?:(a|b|rc)(%s)|\.(post|dev)(%s))?" %
                    (_NUM, _NUM, _NUM, _NUM, _NUM))
_CRANE_EPOCH = re.compile(r"(%s):(.*)" % _NUM, re.S)
_CRANE_PART = re.compile(r"[0-9A-Za-z.+~]+")
_DIGITS = re.compile(r"[0-9]+")
_NUMONLY = re.compile(_NUM)
_SUFFIX_RANK = {"dev": 0, "a": 1, "b": 2, "rc": 3, "post": 5}
_PAIRS = 40          # 64 characters hold at most 33 (non-digit, digit) run pairs
_NEUTRAL = ((0,), 0)


def _plain(t):
    m = _PLAIN.fullmatch(t)
    return tuple(int(g) for g in m.groups()) if m else None


def _wren(t):
    m = _WREN.fullmatch(t)
    if not m:
        return None
    core = tuple(int(g) for g in m.groups()[:3])
    pre = m.group(4)
    if pre is None:
        return core + ((1,),)
    ids = []
    for ident in pre.split("."):
        if ident.isdigit():
            if not _NUMONLY.fullmatch(ident):
                return None
            ids.append((1, int(ident), ""))
        else:
            ids.append((0, 0, ident))
    return core + ((0, tuple(ids)),)


def _heron(t):
    m = _HERON.fullmatch(t)
    if not m:
        return None
    epoch = int(m.group(1)) if m.group(1) is not None else 0
    rel = [int(x) for x in m.group(2).split(".")]
    rel += [0] * (5 - len(rel))
    if m.group(3) is not None:
        rank, num = _SUFFIX_RANK[m.group(3)], int(m.group(4))
    elif m.group(5) is not None:
        rank, num = _SUFFIX_RANK[m.group(5)], int(m.group(6))
    else:
        rank, num = 4, 0
    return (epoch, tuple(rel), rank, num)


def _char(c):
    if c == "~":
        return -1
    if c == ".":
        return 200
    if c == "+":
        return 201
    return ord(c)


def _crane_part(s):
    pairs, i, n = [], 0, len(s)
    while i < n:
        j = i
        while j < n and not s[j].isdigit():
            j += 1
        nd = tuple(_char(c) for c in s[i:j]) + (0,)
        k = j
        while k < n and s[k].isdigit():
            k += 1
        digits = s[j:k]
        if len(digits) > 9:
            return None
        pairs.append((nd, int(digits) if digits else 0))
        i = k
    if not pairs:
        pairs.append(_NEUTRAL)
    pairs += [_NEUTRAL] * (_PAIRS - len(pairs))
    return tuple(pairs)


def _crane(t):
    epoch, rest = 0, t
    if ":" in t:
        m = _CRANE_EPOCH.fullmatch(t)
        if not m:
            return None
        epoch, rest = int(m.group(1)), m.group(2)
    if "-" in rest:
        up, rev = rest.split("-", 1)
    else:
        up, rev = rest, "0"
    if not up or not up[0].isdigit() or not _CRANE_PART.fullmatch(up) or not _CRANE_PART.fullmatch(rev):
        return None
    a, b = _crane_part(up), _crane_part(rev)
    if a is None or b is None:
        return None
    return (epoch, a, b)


_PARSERS = {"plain": _plain, "wren": _wren, "heron": _heron, "crane": _crane}


@lru_cache(maxsize=65536)
def _key(eco, text):
    return _PARSERS[eco](text)


def key(eco, text):
    if eco not in _PARSERS or not isinstance(text, str) or len(text) > 64:
        return None
    return _key(eco, text)


def in_range(eco, vkey, rng):
    """vkey: key of the version; rng: {"introduced": str|None, "fixed": str|None} in ecosystem eco."""
    lo, hi = rng["introduced"], rng["fixed"]
    if lo is not None and vkey < key(eco, lo):
        return False
    if hi is not None and vkey >= key(eco, hi):
        return False
    return True


def in_any(eco, vkey, ranges):
    return any(in_range(eco, vkey, r) for r in ranges)
