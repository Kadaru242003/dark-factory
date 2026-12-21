"""Plan selection (the scored choice). Pure: no HTTP or storage types.

select_plan(day, slots, deployments, advisories, releases, exposures, frozen, vkey)
  pkg is the tuple (ecosystem, name) everywhere.
  deployments: {id: {"criticality": int, "windows": [int], "packages": {pkg: version_text}}}
  advisories:  {id: {"pkg", "ranges": [{"introduced","fixed"}], "severity", "exploited_day"}}
  releases:    {pkg: [version_text, ...]} released and not yanked
  exposures:   [{"deployment_id","advisory_id","pkg","version","opened_day","fix_by"}]
  frozen:      ids of deployments frozen on `day`
  vkey(ecosystem, text) -> ordered key of a version in that ecosystem (equal key = same version)
returns [(deployment_id, pkg, version_text)] obeying spec rules 3 and 4: upgrades take at most
`slots` slots (a plain upgrade takes one slot; upgrades of one other-ecosystem package to one
version share one), at most one upgrade per (deployment, package), only unfrozen deployments in
their windows, only to a released, unyanked version newer than the one running, and fewer than
`slots` slots only when no further upgrade would close an open exposure.

select_plan (the served policy): for each (deployment, package) every closing version has a net
gain (weight of exposures it closes minus weight of exposures it would open). Upgrades that
share a slot form a group; groups are taken greedily by the gain of their unassigned members
until the slots are used or nothing closes (rule 4). Among equal groups of one package it takes
the middle version, which hedges against advisories not yet published. select_baseline is the
section 14 starting policy, kept for measurement only.
"""
import heapq

from weights import weight


class _Keys:
    def __init__(self, vkey):
        self.vkey, self.cache = vkey, {}

    def __call__(self, eco, text):
        k = (eco, text)
        r = self.cache.get(k)
        if r is None:
            r = self.cache[k] = self.vkey(eco, text)
        return r


def _covered(vk, eco, key, ranges):
    for r in ranges:
        lo, hi = r["introduced"], r["fixed"]
        if (lo is None or key >= vk(eco, lo)) and (hi is None or key < vk(eco, hi)):
            return True
    return False


def _sorted_releases(releases, vk):
    out = {}
    for pkg, texts in releases.items():
        out[pkg] = sorted(((vk(pkg[0], t), t) for t in texts), key=lambda x: x[0])
    return out


def select_baseline(day, slots, deployments, advisories, releases, exposures, frozen, vkey):
    vk = _Keys(vkey)
    rel = _sorted_releases(releases, vk)
    ranked = []
    for e in exposures:
        dep_id = e["deployment_id"]
        dep = deployments[dep_id]
        if dep_id in frozen or day % 7 not in dep["windows"]:
            continue
        adv = advisories[e["advisory_id"]]
        pkg = e["pkg"]
        run = vk(pkg[0], e["version"])
        closers = [(k, t) for k, t in rel.get(pkg, ()) if k > run
                   and not _covered(vk, pkg[0], k, adv["ranges"])]
        if closers:
            w = weight(dep["criticality"], adv["severity"], adv["exploited_day"], e["fix_by"], day)
            ranked.append((-w, dep_id, e["advisory_id"], pkg, closers))
    ranked.sort(key=lambda r: r[:3])
    chosen, seen, shared, used = [], set(), set(), 0
    for _, dep_id, _adv, pkg, closers in ranked:
        if used >= slots:
            break
        if (dep_id, pkg) in seen:
            continue
        for k, t in closers:
            own = pkg[0] != "plain" and (pkg, k) in shared
            if own or used + 1 <= slots:
                seen.add((dep_id, pkg))
                chosen.append((dep_id, pkg, t))
                if not own:
                    used += 1
                    if pkg[0] != "plain":
                        shared.add((pkg, k))
                break
    return chosen


def select_plan(day, slots, deployments, advisories, releases, exposures, frozen, vkey, requires=None):
    if slots <= 0:
        return []
    vk = _Keys(vkey)
    rel = _sorted_releases(releases, vk)
    by_pair = {}
    for e in exposures:
        dep_id = e["deployment_id"]
        if dep_id not in frozen and day % 7 in deployments[dep_id]["windows"]:
            by_pair.setdefault((dep_id, e["pkg"]), []).append(e)
    adv_by_pkg = {}
    for aid, a in advisories.items():
        adv_by_pkg.setdefault(a["pkg"], []).append((aid, a))
    # groups: (pkg, version index, pair-or-None) -> {pair: (gain, text)}
    groups = {}
    pkg_order = {}
    for (dep_id, pkg), exps in by_pair.items():
        eco = pkg[0]
        crit = deployments[dep_id]["criticality"]
        run = vk(eco, exps[0]["version"])
        open_ids = {e["advisory_id"] for e in exps}
        others = [a for aid, a in adv_by_pkg.get(pkg, ()) if aid not in open_ids]
        pkg_order.setdefault(pkg, len(pkg_order))
        for vi, (k, t) in enumerate(rel.get(pkg, ())):
            if k <= run:
                continue
            closed, any_close = 0, False
            for e in exps:
                a = advisories[e["advisory_id"]]
                if not _covered(vk, eco, k, a["ranges"]):
                    any_close = True
                    closed += weight(crit, a["severity"], a["exploited_day"], e["fix_by"], day)
            if not any_close:
                continue
            opened = sum(weight(crit, a["severity"], a["exploited_day"], day, day)
                         for a in others if _covered(vk, eco, k, a["ranges"]))
            gk = (pkg, vi, (dep_id, pkg) if eco == "plain" else None)
            groups.setdefault(gk, {})[(dep_id, pkg)] = (closed - opened, t)
    assigned, out, used, taken = set(), [], 0, set()

    def marginal(gk):
        gains = [g for pair, (g, _) in groups[gk].items() if pair not in assigned]
        if not gains:
            return None
        pos = sum(g for g in gains if g > 0)
        return pos if pos > 0 else max(gains)

    heap = []
    for gk in groups:
        m = marginal(gk)
        heap.append((-m, pkg_order[gk[0]], gk[1], gk[2] or ("",), gk))
    heapq.heapify(heap)
    while heap and used < slots:
        top = heapq.heappop(heap)
        m = marginal(top[4])
        if m is None:
            continue
        if -m != top[0]:
            heapq.heappush(heap, (-m, top[1], top[2], top[3], top[4]))
            continue
        ties = [top]
        held = []
        while heap and heap[0][0] == top[0] and heap[0][1] == top[1] and heap[0][3] == top[3]:
            e = heapq.heappop(heap)
            m2 = marginal(e[4])
            if m2 is None:
                continue
            if -m2 != e[0]:
                heapq.heappush(heap, (-m2, e[1], e[2], e[3], e[4]))
            else:
                ties.append(e)
        ties.sort(key=lambda x: (x[2], x[3]))
        pick = ties[len(ties) // 2]
        for e in ties:
            if e is not pick:
                held.append(e)
        for e in held:
            heapq.heappush(heap, e)
        members = [(pair, g, t) for pair, (g, t) in groups[pick[4]].items() if pair not in assigned]
        pos = [x for x in members if x[1] > 0] or [max(members, key=lambda x: x[1])]
        for pair, _g, t in pos:
            assigned.add(pair)
            out.append((pair[0], pair[1], t))
        if pick[4] not in taken:
            taken.add(pick[4])
            used += 1
        left = marginal(pick[4])
        if left is not None:      # members with no gain stay candidates (rule 4)
            heapq.heappush(heap, (-left, pick[1], pick[2], pick[3], pick[4]))
    return out
