"""Plan selection (the scored choice). Pure: no HTTP or storage types.

select_plan(day, slots, deployments, advisories, releases, exposures=None)
  deployments: {id: {"criticality": int, "windows": [int], "packages": {pkg: version_str}}}
  advisories:  {id: {"package", "ranges": [{"introduced","fixed"}], "severity", "exploited_day"}}
  releases:    {pkg: [version_str, ...]} sorted oldest to newest
  exposures:   [{"deployment_id","advisory_id","package","version","opened_day","fix_by"}]
returns [(deployment_id, package, version_str)] obeying spec rules 3 and 4.
"""
from versions import parse, in_any


def weight(dep, adv, exp, day):
    w = dep["criticality"] * adv["severity"]
    if adv["exploited_day"] is not None and adv["exploited_day"] <= day:
        w *= 10
    if day > exp["fix_by"]:
        w *= 5
    return w


def _closing_version(running, pkg, adv, releases):
    """Oldest released version newer than running outside every range of adv."""
    run = parse(running)
    for v in releases.get(pkg, ()):
        pv = parse(v)
        if pv > run and not in_any(pv, adv["ranges"]):
            return v
    return None


def select_plan(day, slots, deployments, advisories, releases, exposures=None):
    ranked = []
    for e in exposures or ():
        dep = deployments[e["deployment_id"]]
        if day % 7 not in dep["windows"]:
            continue
        adv = advisories[e["advisory_id"]]
        target = _closing_version(e["version"], e["package"], adv, releases)
        if target is None:
            continue
        ranked.append((-weight(dep, adv, e, day), e["deployment_id"], e["advisory_id"], e["package"], target))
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
