#!/usr/bin/env python3
"""GitLab 双档天梯分片：600局=1800/2000各300，红黑各300(每档红黑各150)。
50片每片12局=6对：同档同局号的红黑两局(同开局首着)落同一片同一主机，
红黑对照不被主机差异污染。POOL_SIZE=2(一核一进程)。
"""
import os, subprocess, sys
shard=int(os.environ['SHARD']); total=50
pairs=[(elo,i) for elo in (1800,2000) for i in range(150)]
mine=[p for n,p in enumerate(pairs) if n%total==shard]
assert len(mine)==6, len(mine)
out=f'ladder-out-{shard}'; os.makedirs(out,exist_ok=True)
subprocess.run([sys.executable,'host_info_r41.py',f'{out}/host.json'],check=True)
for elo in (1800,2000):
    idxs=[i for e,i in mine if e==elo]
    if not idxs: continue
    for color in ('red','black'):
        env=dict(os.environ,COLOR=color,GAMES='150',POOL_SIZE='2',MODE='play',
                 IDXS=','.join(map(str,idxs)),SHARD_INDEX=str(shard),SHARD_TOTAL=str(total),
                 MANIFEST=f'match_manifest_ladder_gitlab_{elo}_r41.json',OUT_DIR=out)
        print(f'shard {shard}: elo{elo} {color} {idxs}',flush=True)
        subprocess.run([sys.executable,'-u','run_ladder_r41.py'],env=env,check=True)
print(f'shard {shard} done: 12 games (6 red/black pairs)')
