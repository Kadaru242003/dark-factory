"""Plan selection (the scored choice). Pure: no HTTP or storage types.

select_plan(day, slots, deployments, advisories, releases, exposures=None)
  deployments: {id: {"criticality": int, "windows": [int], "packages": {pkg: version_str}}}
  advisories:  {id: {"package", "ranges": [{"introduced","fixed"}], "severity", "exploited_day"}}
  releases:    {pkg: [version_str, ...]} sorted oldest to newest
  exposures:   [{"deployment_id","advisory_id","package","version","opened_day","fix_by"}]
returns [(deployment_id, package, version_str)] obeying spec rules 3 and 4: at most `slots`
upgrades, one per (deployment, package), only in-window deployments, only to a released
version newer than the one running, and fewer than `slots` only when no further upgrade would
close an open exposure.

select_plan (the served policy): per (deployment, package) pick the closing version with the
best net gain (weight of exposures it closes minus weight of exposures it would open; ties to
the middle of the tied versions, which hedges against advisories not yet published), then take the `slots` best pairs. select_baseline is the S14 starting policy,
kept for measurement only.
"""
from versions import parse, in_any
from weights import weight


def _w(dep, adv, e, day):
    return weight(dep["criticality"], adv["severity"], adv["exploited_day"], e["fix_by"], day)


def _closing_version(running, pkg, adv, releases):
    """Oldest released version newer than running outside every range of adv."""
    run = parse(running)
    for v in releases.get(pkg, ()):
        pv = parse(v)
        if pv > run and not in_any(pv, adv["ranges"]):
            return v
    return None


def select_baseline(day, slots, deployments, advisories, releases, exposures=None):
    ranked = []
    for e in exposures or ():
        dep = deployments[e["deployment_id"]]
        if day % 7 not in dep["windows"]:
            continue
        adv = advisories[e["advisory_id"]]
        target = _closing_version(e["version"], e["package"], adv, releases)
        if target is None:
            continue
        ranked.append((-_w(dep, adv, e, day), e["deployment_id"], e["advisory_id"], e["package"], target))
    ranked.sort()
    chosen, seen = [], set()
    for _, dep_id, _adv, pkg, target in ranked:
        if len(chosen) >= slots:
            break
        if (dep_id, pkg) in seen:
            continue
        seen.add((dep_id, pkg))
        chosen.append((dep_id, pkg, target))
    return chosen


def select_plan(day, slots, deployments, advisories, releases, exposures=None):
    if slots <= 0:
        return []
    by_pair = {}
    for e in exposures or ():
        if day % 7 in deployments[e["deployment_id"]]["windows"]:
            by_pair.setdefault((e["deployment_id"], e["package"]), []).append(e)
    items = []
    for (dep_id, pkg), exps in by_pair.items():
        crit = deployments[dep_id]["criticality"]
        run = parse(exps[0]["version"])
        open_ids = {e["advisory_id"] for e in exps}
        others = [a for aid, a in advisories.items() if a["package"] == pkg and aid not in open_ids]
        best = None
        cands = []
        for v in releases.get(pkg, ()):
            pv = parse(v)
            if pv <= run:
                continue
            closing = [e for e in exps if not in_any(pv, advisories[e["advisory_id"]]["ranges"])]
            if not closing:
                continue
            closed = sum(weight(crit, advisories[e["advisory_id"]]["severity"],
                                advisories[e["advisory_id"]]["exploited_day"], e["fix_by"], day)
                         for e in closing)
            opened = sum(weight(crit, a["severity"], a["exploited_day"], day, day)
                         for a in others if in_any(pv, a["ranges"]))
            cands.append((closed - opened, pv, v))
        if cands:
            top = max(c[0] for c in cands)
            ties = sorted(c for c in cands if c[0] == top)
            pick = ties[len(ties) // 2]
            best = ((pick[0], pick[1]), pick[2])
        if best is not None:
            items.append((-best[0][0], dep_id, pkg, best[1]))
    items.sort()
    return [(d, p, v) for _, d, p, v in items[:slots]]
