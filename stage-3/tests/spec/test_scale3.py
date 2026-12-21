import random, time
from h3 import *

LIMIT = 0.5          # half of the 1 s per-request limit


def timed(fn, *a, **k):
    t = time.time()
    r = fn(*a, **k)
    return r, time.time() - t


class Scale(Base):
    # ---------------------------------------------------------------- REQ-21 (response time with requires, via, as_of)
    def test_req_21_s3_largest_size_every_request_within_half_the_limit(self):
        r = random.Random(3)
        deps = [{"deployment_id": "w%03d" % i, "team_id": "t1" if i % 2 else "t2", "criticality": r.randint(1, 5),
                 "windows": sorted(r.sample(range(7), r.randint(2, 5)))} for i in range(300)]
        reset({"teams": [{"team_id": "t1", "token": T1}, {"team_id": "t2", "token": T2}], "deployments": deps,
               "feed_token": FEED, "scanner_token": SCAN, "ops_token": OPS})
        names = ["p%02d" % i for i in range(100)]
        vers = ["1.0.0", "1.1.0", "1.2.0", "2.0.0", "2.1.0", "3.0.0"]
        slow = []
        for n in names:
            for v in vers:
                reqs, picks = [], r.sample([x for x in names if x != n], r.randint(0, 4))
                for o in picks:
                    lo = r.choice([None, "1.0.0", "1.1.0"])
                    hi = r.choice([None, "2.0.0", "3.0.0"])
                    reqs.append(R(o, lo, hi))
                (s, b), dt = timed(rel3, n, v, 0, reqs)
                self.assertEqual(s, 201, b)
                slow.append(("release", dt))
        run = {}
        for d in deps:
            pk = r.sample(names, 30)
            run[d["deployment_id"]] = {p: r.choice(vers[:3]) for p in pk}
            (s, b), dt = timed(scan, d["deployment_id"], sorted(run[d["deployment_id"]].items()), 0)
            self.assertEqual(s, 200, b)
            slow.append(("scan", dt))
        for i in range(100):
            n = r.choice(names)
            lo = r.choice([None, "1.0.0"])
            hi = r.choice(["1.2.0", "2.0.0", "2.1.0", "3.0.0"])
            (s, b), dt = timed(advisory, "AD%03d" % i, n, [rng(lo, hi)], r.choice([20, 50, 75, 95]), 100, 0)
            self.assertEqual(s, 201, b)
            slow.append(("advisory", dt))
        for day in range(5, 25):
            (s, b), dt = timed(plan, day, 25)
            self.assertEqual(s, 201, b)
            slow.append(("plan day %d" % day, dt))
            touched = {}
            for u in b["plan"]["upgrades"]:
                run[u["deployment_id"]][u["package"]] = u["version"]
                touched[u["deployment_id"]] = 1
            for d in sorted(touched)[:30]:
                (s, b2), dt = timed(scan, d, sorted(run[d].items()), day)
                self.assertEqual(s, 200, b2)
                slow.append(("scan", dt))
            for q in ("/summary", "/exposures?limit=500", "/exposures?limit=500&as_of=%d" % (day // 2), "/summary?as_of=%d" % (day // 2),
                      "/deployments/w007?as_of=%d" % (day // 2), "/exposures?as_of=0&limit=500"):
                (s, b2), dt = timed(call, "GET", q, None, OPS)
                self.assertEqual(s, 200, (q, b2))
                slow.append((q, dt))
        worst = sorted(slow, key=lambda x: -x[1])[:5]
        self.assertLess(worst[0][1], LIMIT, "slowest requests: %s" % worst)
