import sys, json, time
sys.path.insert(0, "/Users/kadaru/sf-final/starfield-buildathon-2026/challenges/exposure/test")
import world_1 as w
url, out = sys.argv[1], sys.argv[2]
specs = [(s, {}) for s in sys.argv[3].split(",") if s] + [(s, w.largest()) for s in sys.argv[4].split(",") if s]
rows = []
for seed, kw in specs:
    seed = int(seed); t0 = time.time()
    q = w.make_quarter(seed, **kw)
    svc = w.Http(url)
    row = {"seed": seed, "size": "largest" if kw else "default"}
    try:
        world = w.World(q, svc, 1); res = world.play(); w.audit(world)
        row.update(ok=True, loss=res.loss, days=res.days)
    except Exception as e:
        row.update(ok=False, error=f"{type(e).__name__}: {str(e)[:300]}")
    row.update(calls=svc.calls, slowest=round(svc.slowest, 4), half_limit_ok=svc.slowest < 0.5, seconds=round(time.time()-t0,1))
    svc.close(); rows.append(row); print(json.dumps(row), flush=True)
    open(out, "a").write(json.dumps(row) + "\n")
bad = [r for r in rows if not r["ok"] or not r["half_limit_ok"]]
print("SIM", "PASS" if not bad else "FAIL", len(rows), "quarters", len(bad), "bad")
