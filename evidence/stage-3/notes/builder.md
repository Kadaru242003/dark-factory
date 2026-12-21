# Builder notes, stage 3
- stage-3/ copied from stage-2. Done in server.py: requires on releases (REQ-1..4), State.via (REQ-5/6), as_of via cached replay of State.log (REQ-13..18), stage-2 import with floor marker (REQ-19/20).
- select_plan gets trailing `requires` arg (proposed to optimizer). Next: real stage-2 export import check, timing with world_3, wait for optimizer commit, then candidate.
- Candidate 5b26b11: verify.sh all checks passed (runs/builder-s3/c6; 459 spec, 19 browser). as_of reads come from xhist/pkg_hist/ch_hist (journal replay was too slow). world_3 largest on 2 CPU/2 GiB, audited clean: seed 2 shared 0.34-0.45 s, 31337 0.44 s, 9002 0.30 s (slowest is POST /plans). Tool: evidence/stage-3/tools/play.py.
