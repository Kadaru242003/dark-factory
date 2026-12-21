"""Plan selection (the scored choice). Pure: no HTTP or storage types.

select_plan(day, slots, deployments, advisories, releases, exposures, frozen, vkey, requires)
  pkg is the tuple (ecosystem, name) everywhere.
  deployments: {id: {"criticality": int, "windows": [int], "packages": {pkg: version_text}}}
  advisories:  {id: {"pkg", "ranges": [{"introduced","fixed"}], "severity", "exploited_day"}}
  releases:    {pkg: [version_text, ...]} released and not yanked
  exposures:   [{"deployment_id","advisory_id","pkg","version","opened_day","fix_by"}]
  frozen:      ids of deployments frozen on `day`
  vkey(ecosystem, text) -> ordered key of a version in that ecosystem (equal key = same version)
  requires:    {pkg: [(version_text, [(dep_pkg, {"introduced": text|None, "fixed": text|None})])]}
               for every released version, yanked ones too; a missing release requires nothing
returns [(deployment_id, pkg, version_text)] obeying spec rules 3 and 4 of stages 1 to 3:
upgrades take at most `slots` slots (a plain upgrade takes one slot; upgrades of one other-ecosystem
package to one version share one), at most one upgrade per (deployment, package), only unfrozen
deployments in their windows, only to a released, unyanked version newer than the one running,
after a deployment's upgrades are carried out together every requirement of and on an upgraded
package holds, and fewer than `slots` slots only when no set of upgrades of one deployment that
rule 3 allows to be added would close an open exposure.

select_plan (the served policy): a candidate is a set of upgrades of one deployment (one upgrade
that breaks no requirement, or that upgrade with the repairs rule 3 needs). Its value is the weight
of the exposures it closes minus the weight of the ones it would open, plus the value it brings to
other deployments through slots it shares. The best value per new slot is taken until the slots are
used or nothing closes (rule 4, checked by an exact search at the end). Among equal candidates it
takes the middle version, which hedges against advisories not yet published.
select_baseline is the stage 3 starting policy, kept for measurement only.
"""
from weights import weight

_NODES = 6000           # exact-search node budget for one select_plan call
_GEN_NODES = 250        # node budget of the narrow search for one candidate
GEN_TOTAL = 10000       # node budget of all narrow searches in one select_plan call
SAMPLE = 2              # closing versions searched at each end when a single upgrade breaks a requirement
DEPTH = 5
REGEN = True               # most upgrades in a set the narrow search builds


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


def _ok(key, lo, hi):
    return key is not None and (lo is None or key >= lo) and (hi is None or key < hi)


class _Ctx:
    def __init__(self, day, slots, deployments, advisories, releases, exposures, frozen, vkey, requires):
        self.day, self.slots = day, slots
        self.vk = _Keys(vkey)
        self.advisories = advisories
        self.deployments = deployments
        self.rel = {pkg: sorted(((self.vk(pkg[0], t), t) for t in texts), key=lambda x: x[0])
                    for pkg, texts in releases.items()}
        self.reqk = {}
        for pkg, rows in (requires or {}).items():
            table = self.reqk.setdefault(pkg, {})
            for text, needs in rows:
                if not needs:
                    continue
                k = self.vk(pkg[0], text)
                if k not in table:
                    table[k] = [(dep, None if r["introduced"] is None else self.vk(pkg[0], r["introduced"]),
                                 None if r["fixed"] is None else self.vk(pkg[0], r["fixed"]))
                                for dep, r in needs]
        self.by_pair = {}
        for e in exposures:
            d = e["deployment_id"]
            if d not in frozen and day % 7 in deployments[d]["windows"]:
                self.by_pair.setdefault((d, e["pkg"]), []).append(e)
        self.adv_by_pkg = {}
        for aid, a in advisories.items():
            self.adv_by_pkg.setdefault(a["pkg"], []).append((aid, a))
        self.gains = {}
        self.gen = [GEN_TOTAL]
        self.memo = {}
        self.rev = {}
        for holder, table in self.reqk.items():
            for needs in table.values():
                for dep, _lo, _hi in needs:
                    self.rev.setdefault(dep, set()).add(holder)
        self.opts = {}
        parent = {}

        def find(x):
            while parent.setdefault(x, x) != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x
        for pkg, table in self.reqk.items():
            for needs in table.values():
                for dep, _lo, _hi in needs:
                    parent[find(pkg)] = find(dep)
        self.comp = {}
        groups = {}
        for x in list(parent):
            groups.setdefault(find(x), []).append(x)
        for members in groups.values():
            members = tuple(sorted(members))
            for x in members:
                self.comp[x] = members

    def needs(self, pkg, key):
        t = self.reqk.get(pkg)
        return t.get(key, ()) if t else ()

    def group(self, d, pkg, key):
        return ("P", d, pkg) if pkg[0] == "plain" else (pkg, key)

    def move_gain(self, d, pkg, key):
        ck = (d, pkg, key)
        g = self.gains.get(ck)
        if g is not None:
            return g
        eco = pkg[0]
        crit = self.deployments[d]["criticality"]
        exps = self.by_pair.get((d, pkg), ())
        open_ids = set()
        closed = 0
        for e in exps:
            a = self.advisories[e["advisory_id"]]
            open_ids.add(e["advisory_id"])
            if not _covered(self.vk, eco, key, a["ranges"]):
                closed += weight(crit, a["severity"], a["exploited_day"], e["fix_by"], self.day)
        opened = 0
        for aid, a in self.adv_by_pkg.get(pkg, ()):
            if aid not in open_ids and _covered(self.vk, eco, key, a["ranges"]):
                opened += weight(crit, a["severity"], a["exploited_day"], self.day, self.day)
        g = self.gains[ck] = closed - opened
        return g


class _Dep:
    def __init__(self, ctx, dep_id):
        self.ctx, self.id = ctx, dep_id
        pk = ctx.deployments[dep_id]["packages"]
        self.run = {p: ctx.vk(p[0], v) for p, v in pk.items()}
        self.moved = set()
        self.cands = []
        self.exhausted = False
        self._users = None

    def users(self, q):
        if self._users is None:
            u = {}
            for h, k in self.run.items():
                for dep, lo, hi in self.ctx.needs(h, k):
                    u.setdefault(dep, []).append((h, lo, hi))
            self._users = u
        return self._users.get(q, ())

    def problem(self, chosen):
        """First requirement of or on a moved package that would not hold, else None."""
        run, ctx = self.run, self.ctx

        def rget(p):
            c = chosen.get(p)
            return c[0] if c is not None else run.get(p)
        for q in (*self.moved, *chosen):
            k = rget(q)
            for dep, lo, hi in ctx.needs(q, k):
                if not _ok(rget(dep), lo, hi):
                    return q, dep, lo, hi
            for h, lo, hi in self.users(q):
                if h in chosen or h in self.moved:
                    continue
                if not _ok(k, lo, hi):
                    return h, q, lo, hi
        return None

    def single_ok(self, pkg, key):
        """Whether moving only `pkg` to `key` leaves every requirement of and on it holding."""
        run = self.run
        for dep, lo, hi in self.ctx.needs(pkg, key):
            if not _ok(run.get(dep), lo, hi):
                return False
        for _h, lo, hi in self.users(pkg):
            if not _ok(key, lo, hi):
                return False
        return True

    def apply(self, moves):
        for pkg, key, _t in moves:
            self.run[pkg] = key
            self.moved.add(pkg)
        self._users = None
        self.exhausted = False

    def closers(self, pkg):
        ctx = self.ctx
        exps = ctx.by_pair.get((self.id, pkg), ())
        run = self.run[pkg]
        out = []
        for k, t in ctx.rel.get(pkg, ()):
            if k <= run:
                continue
            for e in exps:
                if not _covered(ctx.vk, pkg[0], k, ctx.advisories[e["advisory_id"]]["ranges"]):
                    out.append((k, t))
                    break
        return out


def _cost(chosen, d, taken):
    n = 0
    ctx = d.ctx
    for pkg, (key, _t) in chosen.items():
        if ctx.group(d.id, pkg, key) not in taken:
            n += 1
    return n


def _problem(d, chosen, cur, touched=None):
    """First requirement of or on a moved package that would not hold in `cur` (the running
    versions with `chosen` applied), as (holder, required package, lo, hi), else None."""
    ctx, moved = d.ctx, d.moved
    for group in (moved, chosen):
        for q in group:
            k = cur[q]
            if touched is not None:
                touched.add(q)
                touched.update(ctx.rev.get(q, ()))
            for dep, lo, hi in ctx.needs(q, k):
                if touched is not None:
                    touched.add(dep)
                if not _ok(cur.get(dep), lo, hi):
                    return q, dep, lo, hi
            for h, lo, hi in d.users(q):
                if h in chosen or h in moved:
                    continue
                if not _ok(k, lo, hi):
                    return h, q, lo, hi
    return None


def _newer(ctx, pkg, r0, lo, hi, wide, use_range):
    """Released versions of `pkg` newer than r0 (inside lo..hi when use_range), as the search offers
    them: all when wide, else the three oldest and the newest."""
    ck = (pkg, r0, lo, hi, wide, use_range)
    r = ctx.opts.get(ck)
    if r is None:
        r = [kt for kt in ctx.rel.get(pkg, ()) if kt[0] > r0 and (not use_range or _ok(kt[0], lo, hi))]
        if not wide and len(r) > 4:
            r = r[:3] + r[-1:]
        ctx.opts[ck] = r
    return r


def _search(d, seed, rem, taken, depth_limit, max_sol, budget, wide, touched=None):
    """Sets of upgrades of `d` that contain `seed` = (pkg, (key, text)) and that rule 3 allows to
    be added, the fewest upgrades first. Each package once; a requirement left broken is mended by
    moving the required package into its range or the requiring one to a newer release."""
    ctx = d.ctx
    sols = []
    cur = dict(d.run)
    check_cost = rem < depth_limit

    for depth in range(1, depth_limit + 1):
        seen = set()

        def dfs(chosen):
            if len(sols) >= max_sol or budget[0] <= 0:
                return
            budget[0] -= 1
            if len(chosen) > 1:
                fk = frozenset((p, c[0]) for p, c in chosen.items())
                if fk in seen:
                    return
                seen.add(fk)
            if (check_cost or len(chosen) > rem) and _cost(chosen, d, taken) > rem:
                return
            prob = _problem(d, chosen, cur, touched)
            if prob is None:
                sols.append(dict(chosen))
                return
            if len(chosen) >= depth:
                return
            holder, dep, lo, hi = prob
            if touched is not None:
                touched.add(holder)
                touched.add(dep)
            opts = []
            if dep in d.run and dep not in d.moved and dep not in chosen:
                opts += [(dep, kt) for kt in _newer(ctx, dep, d.run[dep], lo, hi, wide, True)]
            if holder not in d.moved and holder not in chosen and holder in d.run:
                opts += [(holder, kt) for kt in _newer(ctx, holder, d.run[holder], None, None, wide, False)]
            for p, kt in opts:
                chosen[p] = kt
                old = cur[p]
                cur[p] = kt[0]
                dfs(chosen)
                cur[p] = old
                del chosen[p]
                if len(sols) >= max_sol or budget[0] <= 0:
                    return
        cur[seed[0]] = seed[1][0]
        dfs({seed[0]: seed[1]})
        cur[seed[0]] = d.run[seed[0]]
        if sols or budget[0] <= 0:
            break
    return sols


def _cands_for(d, taken, rem):
    """Narrow candidate generation for deployment `d` in its current state."""
    ctx = d.ctx
    out, seen = [], set()
    pkgs = sorted(p for p in ctx.pair_index.get(d.id, ()) if p in d.run and p not in d.moved)
    for pkg in pkgs:
        closers = d.closers(pkg)
        for ci, (key, text) in enumerate(closers):
            chosen = {pkg: (key, text)}
            if not d.moved and d.single_ok(pkg, key):
                sols = [chosen]
            elif d.moved and d.problem(chosen) is None:
                sols = [chosen]
            else:
                if not (ci < SAMPLE or ci >= len(closers) - SAMPLE):
                    continue
                if ctx.gen[0] <= 0:
                    continue
                mk = (pkg, key, frozenset(d.moved))
                sols = None
                for tp, tv, found in ctx.memo.get(mk, ()):
                    if all(d.run.get(p) == v for p, v in zip(tp, tv)):
                        sols = found
                        break
                if sols is None:
                    spend = [min(_GEN_NODES, ctx.gen[0])]
                    touched = {pkg}
                    sols = _search(d, (pkg, (key, text)), ctx.slots, set(), DEPTH, 2, spend, False, touched)
                    ctx.gen[0] -= min(_GEN_NODES, ctx.gen[0]) - spend[0]
                    if spend[0] > 0:        # a search cut short by the budget is not reusable
                        tp = tuple(sorted(touched))
                        ctx.memo.setdefault(mk, []).append((tp, tuple(d.run.get(p) for p in tp), sols))
            for s in sols:
                fk = frozenset((p, c[0]) for p, c in s.items())
                if fk in seen:
                    continue
                seen.add(fk)
                moves = tuple(sorted((p, c[0], c[1]) for p, c in s.items()))
                gain = sum(ctx.move_gain(d.id, p, k) for p, k, _t in moves)
                out.append((gain, moves, d.id, [ctx.group(d.id, p, k) for p, k, _t in moves]))
    return out


def _subsets(u):
    n = len(u)
    return [frozenset(u[i] for i in range(n) if m >> i & 1) for m in range(1, 1 << n)]


def select_plan(day, slots, deployments, advisories, releases, exposures, frozen, vkey,
                requires=None):
    if slots <= 0:
        return []
    ctx = _Ctx(day, slots, deployments, advisories, releases, exposures, frozen, vkey, requires)
    ctx.pair_index = {}
    for (dep_id, pkg) in ctx.by_pair:
        ctx.pair_index.setdefault(dep_id, []).append(pkg)
    deps = {}
    def urgency(dep_id):
        crit = deployments[dep_id]["criticality"]
        best = 0
        for pkg in ctx.pair_index[dep_id]:
            for e in ctx.by_pair[(dep_id, pkg)]:
                a = advisories[e["advisory_id"]]
                w = weight(crit, a["severity"], a["exploited_day"], e["fix_by"], day)
                if w > best:
                    best = w
        return -best, dep_id
    for dep_id in sorted(ctx.pair_index, key=urgency):
        d = deps[dep_id] = _Dep(ctx, dep_id)
        d.cands = _cands_for(d, set(), slots)
    out, used, taken = [], 0, set()
    budget = [_NODES]

    def take(c):
        nonlocal used
        d = deps[c[2]]
        for g in c[3]:
            if g not in taken:
                taken.add(g)
                used += 1
        for p, k, t in c[1]:
            out.append((c[2], p, t))
        d.apply(c[1])
        if REGEN:
            d.cands = _cands_for(d, taken, slots - used)
        else:
            keep = []
            for o in d.cands:
                chosen = {p: (k, t) for p, k, t in o[1]}
                if not any(p in d.moved for p in chosen) and d.problem(chosen) is None:
                    keep.append(o)
            d.cands = keep

    while True:
        rem = slots - used
        free = {}
        entries = []
        bonus = {}
        for d in deps.values():
            for c in d.cands:
                u = [g for g in c[3] if g not in taken]
                n = len(u)
                if n == 0:
                    if c[0] > 0 and (c[2] not in free or c[0] > free[c[2]][0]):
                        free[c[2]] = c
                elif n <= rem:
                    entries.append((c, u, n))
                    if n <= 3 and c[0] > 0 and all(g[0] != "P" for g in u):
                        b = bonus.setdefault(frozenset(u), {})
                        if c[0] > b.get(c[2], 0):
                            b[c[2]] = c[0]
        if free:
            for dep_id in sorted(free):
                take(free[dep_id])
            continue
        if rem <= 0:
            break
        if entries:
            scored = []
            for c, u, n in entries:
                v = c[0]
                if bonus and n <= 3 and all(g[0] != "P" for g in u):
                    best_of = {}
                    for sub in _subsets(u):
                        for dep_id, g in bonus.get(sub, {}).items():
                            if dep_id != c[2] and g > best_of.get(dep_id, 0):
                                best_of[dep_id] = g
                    v += sum(best_of.values())
                scored.append((v, n, c))
            pos = [s for s in scored if s[0] > 0]
            if pos:
                best = max(round(s[0] / s[1], 6) for s in pos)
                ties = [s for s in pos if round(s[0] / s[1], 6) == best]
                fewest = min(len(s[2][1]) for s in ties)
                ties = [s for s in ties if len(s[2][1]) == fewest]
                sig = min(tuple(p for p, _k, _t in s[2][1]) for s in ties)
                ties = sorted((s for s in ties if tuple(p for p, _k, _t in s[2][1]) == sig),
                              key=lambda s: (tuple(k for _p, k, _t in s[2][1]), s[2][2]))
                take(ties[len(ties) // 2][2])
                continue
            # nothing gains, yet a set that closes an exposure still fits (rule 4)
            top = max(s[0] for s in scored)
            ties = sorted((s for s in scored if s[0] == top),
                          key=lambda s: (s[1], tuple(k for _p, k, _t in s[2][1]), s[2][2]))
            take(ties[0][2])
            continue
        # no narrow candidate fits: look exhaustively before leaving slots unused
        found = None
        for dep_id in sorted(ctx.pair_index):
            d = deps[dep_id]
            if d.exhausted:
                continue
            for pkg in sorted(p for p in ctx.pair_index[dep_id] if p in d.run and p not in d.moved):
                for key, text in d.closers(pkg):
                    sols = _search(d, (pkg, (key, text)), rem, taken, 8, 1, budget, True)
                    if sols:
                        moves = tuple(sorted((p, c[0], c[1]) for p, c in sols[0].items()))
                        found = (sum(ctx.move_gain(dep_id, p, k) for p, k, _t in moves), moves, dep_id,
                                 [ctx.group(dep_id, p, k) for p, k, _t in moves])
                        break
                if found:
                    break
            if found:
                break
            d.exhausted = True
            if budget[0] <= 0:
                break
        if found is None:
            break
        take(found)
    return out


def select_baseline(day, slots, deployments, advisories, releases, exposures, frozen, vkey,
                    requires=None):
    """Stage 3 starting policy (measurement only)."""
    ctx = _Ctx(day, slots, deployments, advisories, releases, exposures, frozen, vkey, requires)
    deps, ranked = {}, []
    for (dep_id, pkg), exps in ctx.by_pair.items():
        d = deps.get(dep_id)
        if d is None:
            d = deps[dep_id] = _Dep(ctx, dep_id)
        crit = deployments[dep_id]["criticality"]
        for e in exps:
            a = advisories[e["advisory_id"]]
            if any(k > d.run[pkg] and not _covered(ctx.vk, pkg[0], k, a["ranges"])
                   for k, _t in ctx.rel.get(pkg, ())):
                w = weight(crit, a["severity"], a["exploited_day"], e["fix_by"], day)
                ranked.append((-w, dep_id, e["advisory_id"], pkg))
    ranked.sort(key=lambda r: r[:3])
    out, used, taken = [], 0, set()
    budget = [10 ** 9]

    def add(d, chosen):
        nonlocal used
        for pkg, (key, text) in sorted(chosen.items()):
            g = ctx.group(d.id, pkg, key)
            if g not in taken:
                taken.add(g)
                used += 1
            out.append((d.id, pkg, text))
        d.apply([(p, c[0], c[1]) for p, c in chosen.items()])

    def closing(d, pkg, adv):
        return [(k, t) for k, t in ctx.rel.get(pkg, ())
                if k > d.run[pkg] and not _covered(ctx.vk, pkg[0], k, adv["ranges"])]

    while True:
        moved = False
        for _w, dep_id, aid, pkg in ranked:
            d = deps[dep_id]
            if pkg in d.moved:
                continue
            for k, t in closing(d, pkg, advisories[aid]):
                chosen = {pkg: (k, t)}
                if _cost(chosen, d, taken) + used <= slots and d.problem(chosen) is None:
                    add(d, chosen)
                    moved = True
                    break
            if moved:
                break
        if moved:
            continue
        for _w, dep_id, aid, pkg in ranked:
            d = deps[dep_id]
            if pkg in d.moved:
                continue
            best = None
            for k, t in closing(d, pkg, advisories[aid]):
                sols = _search(d, (pkg, (k, t)), slots - used, taken, 8, 1, budget, True)
                if sols and (best is None or len(sols[0]) < len(best)):
                    best = sols[0]
            if best:
                add(d, best)
                moved = True
                break
        if not moved:
            return out
