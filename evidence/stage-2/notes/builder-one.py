import sys, time
sys.path.insert(0, "/Users/kadaru/sf-final/starfield-buildathon-2026/challenges/exposure/test")
import world_1, world_2 as w
url, seed, big = sys.argv[1], int(sys.argv[2]), sys.argv[3]=="big"
q=w.make_quarter(seed, **(world_1.largest() if big else {})); svc=world_1.Http(url)
try:
    world=w.World(q, svc, 1); res=world.play(); world_1.audit(world); print("ok", res.loss)
except Exception as e: print("FAIL", repr(e)[:500])
print("slowest", round(svc.slowest,3), "calls", svc.calls)
