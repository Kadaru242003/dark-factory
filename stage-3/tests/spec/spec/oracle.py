"""Reference version order of the stage-2 specification, used only to predict answers."""
import re


def vkey(eco, v):
    if eco == "plain":
        return tuple(int(x) for x in v.split("."))
    if eco == "wren":
        core, _, _b = v.partition("+")
        core, _, pre = core.partition("-")
        base = tuple(int(x) for x in core.split("."))
        if not pre:
            return base + ((1,),)
        ids = [(1, int(i)) if i.isdigit() else (0, i) for i in pre.split(".")]
        return base + ((0, ids),)
    if eco == "heron":
        m = re.fullmatch(r"(?:(\d+)!)?(\d+(?:\.\d+){0,4})(?:(a|b|rc)(\d+)|\.(post|dev)(\d+))?", v)
        ep = int(m.group(1) or 0)
        rel = [int(x) for x in m.group(2).split(".")]
        rel += [0] * (5 - len(rel))
        if m.group(3):
            suf = ({"a": 1, "b": 2, "rc": 3}[m.group(3)], int(m.group(4)))
        elif m.group(5) == "post":
            suf = (5, int(m.group(6)))
        elif m.group(5) == "dev":
            suf = (0, int(m.group(6)))
        else:
            suf = (4, 0)
        return (ep, tuple(rel), suf)
    if eco == "crane":
        ep = 0
        if ":" in v:
            e, v = v.split(":", 1)
            ep = int(e)
        up, _, rev = v.partition("-")
        return (ep, _part(up), _part(rev or "0"))
    raise ValueError(eco)


def _w(c):
    if c == "~":
        return -1
    if c.isalpha():
        return 100 + ord(c)
    if c == ".":
        return 300
    return 301


def _part(s):
    runs = re.findall(r"([^0-9]*)([0-9]*)", s)
    out = []
    for nd, d in runs:
        if nd == "" and d == "" and out:
            continue
        out.append((tuple(_w(c) for c in nd) + (0,), int(d or 0)))
    return out


def cmp(eco, a, b):
    ka, kb = vkey(eco, a), vkey(eco, b)
    if eco == "crane":
        pa, pb = list(ka[1]), list(kb[1])
        ra, rb = list(ka[2]), list(kb[2])
        for x, y in ((pa, pb), (ra, rb)):
            n = max(len(x), len(y))
            x += [((0,), 0)] * (n - len(x))
            y += [((0,), 0)] * (n - len(y))
        ka, kb = (ka[0], pa, ra), (kb[0], pb, rb)
    return (ka > kb) - (ka < kb)


def newer(eco, a, b):
    return cmp(eco, a, b) > 0


def same(eco, a, b):
    return cmp(eco, a, b) == 0
