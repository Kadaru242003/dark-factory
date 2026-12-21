"""Run baseline and candidate on seeds (rules 3 and 4 asserted every day); prints a table.
usage: python3 batch.py SEED... """
import sys, os, json, subprocess
from concurrent.futures import ThreadPoolExecutor
here = os.path.dirname(os.path.abspath(__file__))
def run(a):
    seed, pol = a
    out = subprocess.run([sys.executable, os.path.join(here, "one.py"), str(seed), pol], capture_output=True, text=True)
    if out.returncode: return (seed, pol, None, out.stderr[-400:])
    return (seed, pol, json.loads(out.stdout.strip().splitlines()[-1])["value"], "")
seeds = [int(s) for s in sys.argv[1:]]
with ThreadPoolExecutor(4) as ex:
    res = list(ex.map(run, [(s, p) for s in seeds for p in ("baseline", "candidate")]))
tb = tc = 0
for s in seeds:
    b = next(r for r in res if r[0] == s and r[1] == "baseline"); c = next(r for r in res if r[0] == s and r[1] == "candidate")
    if b[2] is None or c[2] is None:
        print(s, "FAIL", b[3], c[3]); continue
    tb += b[2]; tc += c[2]
    print(s, b[2], c[2], f"{100*(b[2]-c[2])/b[2]:.1f}%")
print("total", tb, tc, f"{100*(tb-tc)/tb:.1f}%")
