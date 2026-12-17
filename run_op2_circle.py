#!/usr/bin/env python3
"""R41 开局补丁第二轮 CircleCI 接管运行器（只做局号调度，赛制零改动）。

背景：Actions run 50069257245 排队疏堵取消，已落盘 941 局（含取消时
if:always() 吐出的半片），缺 1,459 局，缺口不是整片而是逐局的。
本脚本按 INDICES 环境变量给的局号清单调 run_match_r35.play_one——
import run_match_r35 的瞬间 attest 就已执行（引擎/附加文件 sha256、
kwargs 回读、三局面行为指纹，不符拒赛），对手/种子/开局/节点预算
全走原清单 match_manifest_r41_op2.json 与原公式，一行赛制代码不复制。

用法：MODE=play ARM=CTL|PAT COLOR=red|black MANIFEST=match_manifest_r41_op2.json
     INDICES=1,2,3 TAG=<产物标签> POOL_SIZE=4 pypy3 run_op2_circle.py
"""
import json, os, sys
from multiprocessing import Pool

import run_match_r35 as rm  # import 即 attest，验身不过直接退出

if __name__ == '__main__':
    idxs = [int(x) for x in os.environ['INDICES'].split(',') if x.strip()]
    tag = os.environ['TAG']
    assert len(idxs) == len(set(idxs)) and all(0 <= i < 600 for i in idxs)
    print(f'OP2-CIRCLE {rm.ARM} {rm.COLOR} {tag}: {len(idxs)} games {idxs}',
          flush=True)
    with Pool(int(os.environ.get('POOL_SIZE', '4'))) as pool:
        games = list(pool.imap_unordered(rm.play_one, idxs, chunksize=1))
    games.sort(key=lambda g: g['game_index'])
    got = [g['game_index'] for g in games]
    if got != sorted(idxs):
        print(f'HARD ERROR: played {got} != requested {sorted(idxs)}',
              flush=True)
        sys.exit(7)
    rm.atomic_dump(games, os.path.join(
        rm.BASE, f'results-{rm.PREFIX}-{rm.ARM}-{rm.COLOR}-{tag}.json'))
    ow = 'red_win' if rm.COLOR == 'red' else 'black_win'
    w = sum(g['result'] == ow for g in games)
    d = sum(g['result'] == 'draw' for g in games)
    print(f'OP2-CIRCLE DONE {rm.ARM} {rm.COLOR} {tag} {len(games)}局 '
          f'{w}W {d}D {len(games)-w-d}L', flush=True)
