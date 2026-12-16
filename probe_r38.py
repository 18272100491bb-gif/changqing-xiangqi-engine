#!/usr/bin/env python3
"""r38 线2 探针 (b)：28 坏手探针，r32/r33 套件口径（probe_v528 协议：
每例沿棋谱取咱方最后 K=5 回合逐个 best_move，全程同一 Engine 实例，
depth6/6.0s、flat TT、mate_scan 开；坏手数 = 末回合 pick == bad 的例数）。
引擎统一 engine_v516r；候选由环境变量 R38_EVAL 切换（默认关=基线）。
分片 PROBE_SHARD_INDEX/TOTAL，结果 probe-r38-<tag>-shardK.json。
"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('EVAL_NEW', '')
os.environ.setdefault('EVAL_ABLATE', '')
import engine_v516r as ev
from probe_v522 import prefix_states, load_cases

BASE = os.path.dirname(os.path.abspath(__file__))
K = int(os.environ.get('PROBE_K', '5'))
DEPTH, TL = 6, 6.0


def atomic_dump(obj, fn):
    tmp = fn + f'.tmp{os.getpid()}'
    with open(tmp, 'w') as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, fn)


def run_case(case):
    states = prefix_states(ev, case['prefix'])
    ours = [(i, s) for i, s in enumerate(states) if s[1] == case['color']]
    ours = ours[-K:]
    rec = {'tag': case['tag'], 'color': case['color'],
           'plies': [i for i, _ in ours], 'bad': case['bad'], 'picks': []}
    eng = ev.Engine(depth=DEPTH, time_limit=TL, use_book=False,
                    tt_mode='flat', mate_scan=True)
    for i, (board, side, seen) in ours:
        mv, val = eng.best_move(board[:], side, seen=set(seen))
        rec['picks'].append({'ply': i, 'pick': ev.move_to_uci(mv) if mv else None,
                             'val': val})
    return rec


def main():
    si = int(os.environ.get('PROBE_SHARD_INDEX', '0'))
    st = int(os.environ.get('PROBE_SHARD_TOTAL', '1'))
    tag = os.environ.get('PROBE_TAG', 'base')
    cases = [c for i, c in enumerate(load_cases()) if i % st == si]
    print(f'shard {si}/{st}: {len(cases)} cases tag={tag} R38={sorted(ev._R38)}', flush=True)
    rows = []
    for c in cases:
        rec = run_case(c)
        rows.append(rec)
        print(f"{rec['tag']}: last={rec['picks'][-1]['pick']} bad={rec['bad']}", flush=True)
    bad = sum(1 for c in rows if c['picks'] and c['picks'][-1]['pick'] == c['bad'])
    atomic_dump({'shard': si, 'of': st, 'tag': tag, 'cases': rows, 'bad': bad},
                os.path.join(BASE, f'probe-r38-{tag}-shard{si}.json'))
    print(f'AGG tag={tag} bad={bad} of {len(rows)}', flush=True)


if __name__ == '__main__':
    main()
