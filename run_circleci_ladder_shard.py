#!/usr/bin/env python3
"""CircleCI 天梯试水分片：200局=1800档红黑各100，50片每片4局(2对)。

同局号红黑两局(同开局首着)落同一片同一主机，红黑对照不被主机差异
污染。medium 2核：红、黑各一个进程并行(一核一局，同 GitLab small 与
Actions 的一核一局)，每进程先后打2局。分片这么细是因为免费档单 job
约1小时上限：今晚 Actions 无网络场5局/4进程的片跑了7.5-14分钟，带
网络单局估7-12分钟，本场一片两局长，尾巴局也顶不到上限。
"""
import os, subprocess, sys

shard = int(os.environ['SHARD']); total = 50
idxs = [i for i in range(100) if i % total == shard]
assert len(idxs) == 2, idxs
out = f'ladder-out-{shard}'; os.makedirs(out, exist_ok=True)
subprocess.run([sys.executable, 'host_info_r41.py', f'{out}/host.json'], check=True)
procs = []
for color in ('red', 'black'):
    env = dict(os.environ, COLOR=color, GAMES='100', POOL_SIZE='1', MODE='play',
               IDXS=','.join(map(str, idxs)), SHARD_INDEX=str(shard),
               SHARD_TOTAL=str(total),
               MANIFEST='match_manifest_ladder_circleci_1800_r41.json', OUT_DIR=out)
    print(f'shard {shard}: elo1800 {color} {idxs}', flush=True)
    procs.append(subprocess.Popen([sys.executable, '-u', 'run_ladder_r41.py'], env=env))
rcs = [p.wait() for p in procs]
if any(rcs):
    print(f'shard {shard} FAIL rcs={rcs}'); sys.exit(1)
print(f'shard {shard} done: 4 games (2 red/black pairs)')
