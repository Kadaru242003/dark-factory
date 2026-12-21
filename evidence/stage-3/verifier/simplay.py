"""simplay.py URL OUT SPECS: play world_3 quarters against a running service, one at a time.
SPECS is comma-separated seed:profile[:largest]. Each quarter is played to the end, then
world_3.audit (including reads of the past) runs. Any rule break, any answer that differs
from the simulator, or any response at or over 0.5 s (half the 1 s limit) is a failure."""
import sys, json, time
sys.path.insert(0, "/Users/kadaru/sf-final/starfield-buildathon-2026/challenges/exposure/test")
import world_3 as w

url, out = sys.argv[1], sys.argv[2]
rows = []
for spec in sys.argv[3].split(","):
    parts = spec.split(":")
    seed, profile = int(parts[0]), parts[1]
    big = len(parts) > 2 and parts[2] == "largest"
    kw = w.largest(profile) if big else {}
    t0 = time.time()
    row = {"seed": seed, "profile": profile, "size": "largest" if big else "default"}
    svc = w.Http(url)
    try:
        q = w.make_quarter(seed, profile=profile, **kw)
        world = w.World(q, svc, stage=3)
        res = world.play()
        w.audit(world)
        row.update(ok=True, loss=getattr(res, "loss", None), days=getattr(res, "days", None))
    except Exception as e:  # any world error is a failure
        row.update(ok=False, error=f"{type(e).__name__}: {str(e)[:300]}")
    row.update(calls=svc.calls, slowest=round(svc.slowest, 4), half_limit_ok=svc.slowest < 0.5,
               seconds=round(time.time() - t0, 1))
    try:
        svc.close()
    except Exception:
        pass
    rows.append(row)
    print(json.dumps(row), flush=True)
    with open(out, "a") as f:
        f.write(json.dumps(row) + "\n")
bad = [r for r in rows if not r["ok"] or not r["half_limit_ok"]]
print("SIM", "PASS" if not bad else "FAIL", len(rows), "quarters", len(bad), "bad")
