import os,sys,copy
os.environ["BASE_URL"]="http://127.0.0.1:9231"
sys.path.insert(0,"/Users/kadaru/sf-final/band-work/judged-20261221/stage-3/tests/spec")
from test_policy3 import *
seed=int(sys.argv[1]); slots=3
w0=quarter_world(seed)
# baseline path
w=copy.deepcopy(w0); opened={}; A={a["id"]:a for a in w.adv}; crit={d:x["crit"] for d,x in w.deps.items()}
bpath=[]
for day in range(DAYS):
    cur=set()
    for dep,a in w.open_exposures(day):
        cur.add((dep,a["id"])); opened.setdefault((dep,a["id"]),day)
    for k in list(opened):
        if k not in cur: del opened[k]
    fix={k:o+sev_add(A[k[1]]["sev"]) for k,o in opened.items()}
    ups=w.baseline(day,slots,crit,opened,fix)
    for (d,e,p),v in ups.items(): w.run[d][(e,p)]=v
    cur=set()
    for dep,a in w.open_exposures(day):
        cur.add((dep,a["id"])); opened.setdefault((dep,a["id"]),day)
    for k in list(opened):
        if k not in cur: del opened[k]
    bpath.append((risk_after(w,{},day,opened),ups))
w=copy.deepcopy(w0); w.load(0,adv=False); opened={}
for day in range(DAYS):
    for a in w.adv:
        if a["pub"]==day: advisory(a["id"],a["key"][1],[rng(i,f) for i,f in a["ranges"]],a["sev"],100,day,eco=a["key"][0])
    for a in w.adv:
        if a["exp"]==day: call("POST","/advisories/%s/exploited"%a["id"],{"day":day},FEED)
    s,b=plan(day,slots); ups=plan_ups(b)
    for (d,e,p),v in ups.items(): w.run[d][(e,p)]=v
    for d in sorted({k[0] for k in ups}): scan(d,[(k[0],k[1],v) for k,v in sorted(w.run[d].items())],day)
    print(day,"base",bpath[day][0],sorted(bpath[day][1].items()),"\n     svc",summary()["risk"],sorted(ups.items()))
