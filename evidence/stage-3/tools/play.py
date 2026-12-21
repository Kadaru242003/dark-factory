"""play.py BASE_URL SEED PROFILE [small|largest]: play a world_3 quarter against a running service, audit incl. reads of the past, print slowest response."""
import sys, time
sys.path.insert(0, "/Users/kadaru/sf-final/starfield-buildathon-2026/challenges/exposure/test")
import world_3 as w3
url, seed, profile = sys.argv[1], int(sys.argv[2]), sys.argv[3]
size = w3.largest(profile) if len(sys.argv) > 4 and sys.argv[4] == "largest" else {}
q = w3.make_quarter(seed, profile=profile, **size)
http = w3.Http(url)
_orig, slow = http._timed, []
def _t(method, path, **kw):
    t0 = time.monotonic(); r = _orig(method, path, **kw); slow.append((time.monotonic() - t0, method, path, str(kw.get("params"))[:60])); return r
http._timed = _t
world = w3.World(q, http, stage=3)
t = time.time()
res = world.play()
w3.audit(world, days="all" if len(sys.argv) > 5 else None)
print("seed", seed, profile, "ok; slowest %.3f s, calls %d, %.0f s total, result %s" % (http.slowest, http.calls, time.time() - t, res))
print("slowest 3:", sorted(slow, reverse=True)[:3])
