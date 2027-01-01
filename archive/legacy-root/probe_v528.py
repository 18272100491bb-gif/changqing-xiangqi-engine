#!/usr/bin/env python3
"""v5.28 包探针（第三十三轮收尾）：28 例无回头点局面，每例沿棋谱取
咱方最后 K=5 回合逐个 best_move。A=v5.26（提速栈至 step3.2），
B=v5.28（全包：+防护 LMR+NMP 防护+persistent TT）。
与 round31/32 探针的协议差异：每例全程复用同一实例（贴合实战
run_stage4 每局一实例），persistent TT 才能生效；A/B 同协议可比，
跨轮深度数字不可直比。depth6/6.0s、flat TT、mate_scan 开。
分片：PROBE_SHARD_INDEX/PROBE_SHARD_TOTAL 按用例序号取模。
用法: python3 probe_v528.py
"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('EVAL_NEW', '')
os.environ.setdefault('EVAL_ABLATE', '')
import engine_v526 as e16
import engine_v528 as e24
from probe_v522 import prefix_states, load_cases

BASE = os.path.dirname(os.path.abspath(__file__))
K = int(os.environ.get('PROBE_K', '5'))
DEPTH, TL = 6, 6.0


def atomic_dump(obj, fn):
    tmp = fn + f'.tmp{os.getpid()}'
    with open(tmp, 'w') as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, fn)


def run_one(ev, eng, board, color, seen):
    t0 = time.time()
    mv, val = eng.best_move(board[:], color, seen=set(seen))
    st = eng.last_stats
    return {'pick': ev.move_to_uci(mv) if mv else None, 'val': val,
            'completed_depth': st.get('completed_depth'),
            'nodes': eng.nodes, 'seconds': round(time.time() - t0, 2)}


def run_case(case):
    states = prefix_states(e16, case['prefix'])
    ours = [(i, s) for i, s in enumerate(states) if s[1] == case['color']]
    ours = ours[-K:]
    rec = {'tag': case['tag'], 'color': case['color'],
           'plies': [i for i, _ in ours], 'bad': case['bad'],
           'best20': case['best20'], 'A': [], 'B': []}
    for key, ev in (('A', e16), ('B', e24)):
        eng = ev.Engine(depth=DEPTH, time_limit=TL, use_book=False,
                        tt_mode='flat', mate_scan=True)
        for i, (board, side, seen) in ours:
            r = run_one(ev, eng, board, side, seen)
            r['ply'] = i
            rec[key].append(r)
    return rec


def bad_picks(rows, key):
    return sum(1 for c in rows if c[key] and c[key][-1]['pick'] == c['bad'])


def main():
    si = int(os.environ.get('PROBE_SHARD_INDEX', '0'))
    st = int(os.environ.get('PROBE_SHARD_TOTAL', '1'))
    cases = [c for i, c in enumerate(load_cases()) if i % st == si]
    print(f'shard {si}/{st}: {len(cases)} cases K={K}', flush=True)
    rows = []
    for c in cases:
        rec = run_case(c)
        rows.append(rec)
        print(f"{rec['tag']}: A pick={rec['A'][-1]['pick']} (bad={rec['bad']}) "
              f"B pick={rec['B'][-1]['pick']}", flush=True)
    out = {'shard': si, 'of': st, 'cases': rows,
           'badA': bad_picks(rows, 'A'), 'badB': bad_picks(rows, 'B')}
    atomic_dump(out, os.path.join(BASE, f'probe-v528-result-shard{si}.json'))
    print(f'AGG badA={out["badA"]} badB={out["badB"]} of {len(rows)}', flush=True)


if __name__ == '__main__':
    main()
