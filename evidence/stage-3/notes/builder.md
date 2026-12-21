# Builder notes, stage 3
- stage-3/ copied from stage-2. Done in server.py: requires on releases (REQ-1..4), State.via (REQ-5/6), as_of via cached replay of State.log (REQ-13..18), stage-2 import with floor marker (REQ-19/20).
- select_plan gets trailing `requires` arg (proposed to optimizer). Next: real stage-2 export import check, timing with world_3, wait for optimizer commit, then candidate.
