#!/usr/bin/env python3
"""v5.22 测速探针（第三十一轮）：时限驱动迭代加深的实测收益。

问题：第三十轮实锤——depth 硬顶 6、95% 回合打满，TT 跨步省下的节点
无处兑换，瓶颈是搜索口径本身。v5.22 放开深度上限到 12、改时限驱动
（软停=已用时超主预算 58% 不开新层；硬顶截断层整层丢弃）。
探针集与第三十轮完全相同：28 例（执黑13 + 执红15，均带 moves_prefix），
每例沿棋谱取咱方最后 K=5 个回合（含探针局面本身）按对局顺序逐个
best_move：
- A 对照：v5.16r，每回合新建实例（现行定版口径 depth6/6.0s）；
- C 主测：v5.22，整例共用一个实例（new_game 开局），深度上限 12、
  时限 6.0s、tt_persistent 默认开。
看 C 相对 A：完成深度分布（中位/众数须实打实上移）、单步耗时 max/p90
须守住 6s 硬顶（对照 A 同轮 max）、选点稳定性（与 A 一致率 + 探针局
面本身坏手被选数）。
分片：PROBE_SHARD_INDEX/PROBE_SHARD_TOTAL 按用例序号取模。
用法: python3 probe_v522.py
"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('EVAL_NEW', '')
os.environ.setdefault('EVAL_ABLATE', '')
import engine_v516r as e16
import engine_v522 as e22

BASE = os.path.dirname(os.path.abspath(__file__))
K = int(os.environ.get('PROBE_K', '5'))
DEPTH, TL = 6, 6.0
CAP22, TL22 = 12, 6.0


def atomic_dump(obj, fn):
    tmp = fn + f'.tmp{os.getpid()}'
    with open(tmp, 'w') as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, fn)


def load_cases():
    cases = []
    for fn, color, tag in (('probe-blk4-positions.json', 'b', 'blk4'),
                           ('probe-s4-positions.json', 'r', 's4')):
        for c in json.load(open(os.path.join(BASE, fn))):
            cases.append({'tag': f"{tag}#{c['idx']}", 'color': color,
                          'prefix': c['moves_prefix'],
                          'bad': c.get('bad'), 'best20': c.get('best20')})
    return cases


def prefix_states(ev, prefix):
    """返回 [(board, side, seen_set)]：第 i 项为走完 prefix[:i] 后的局面
    （i 从 0 到 len(prefix)），side 为该局面行棋方，seen 为截至该局面的
    全部局面 FEN 集合（同 runner 传给 best_move 的口径）。"""
    b, _ = ev.parse_fen(ev.START_FEN)
    states = []
    seen = set()
    boards = [b[:]]
    seen.add(ev.to_fen(b, 'r'))
    for i, u in enumerate(prefix):
        f, t = ev.uci_to_move(u)
        b[t] = b[f]; b[f] = None
        boards.append(b[:])
        seen.add(ev.to_fen(b, 'b' if i % 2 == 0 else 'r'))
    seen_snapshot = set(seen)
    # seen 需按局面逐个截断：重建每步的 seen 集合
    seen = set()
    b2, _ = ev.parse_fen(ev.START_FEN)
    seen.add(ev.to_fen(b2, 'r'))
    per_step_seen = [set(seen)]
    for i, u in enumerate(prefix):
        f, t = ev.uci_to_move(u)
        b2[t] = b2[f]; b2[f] = None
        seen.add(ev.to_fen(b2, 'b' if i % 2 == 0 else 'r'))
        per_step_seen.append(set(seen))
    for i, board in enumerate(boards):
        states.append((board, 'r' if i % 2 == 0 else 'b', per_step_seen[i]))
    assert seen_snapshot == per_step_seen[-1]
    return states


def run_one(ev, eng, board, color, seen):
    t0 = time.time()
    mv, val = eng.best_move(board[:], color, seen=set(seen))
    st = eng.last_stats
    return {'pick': ev.move_to_uci(mv) if mv else None, 'val': val,
            'completed_depth': st.get('completed_depth'),
            'nodes': eng.nodes, 'tt_size': st.get('tt_size'),
            'seconds': round(time.time() - t0, 2)}


def run_case(case):
    states = prefix_states(e16, case['prefix'])
    ours = [(i, s) for i, s in enumerate(states) if s[1] == case['color']]
    ours = ours[-K:]
    rec = {'tag': case['tag'], 'color': case['color'],
           'plies': [i for i, _ in ours], 'bad': case['bad'],
           'best20': case['best20'], 'A': [], 'C': []}
    # A：v516r 每回合新实例
    for i, (board, side, seen) in ours:
        eng = e16.Engine(depth=DEPTH, time_limit=TL, use_book=False,
                         tt_mode='flat', mate_scan=True)
        r = run_one(e16, eng, board, side, seen)
        r['ply'] = i
        rec['A'].append(r)
    # C：v522 整例一个实例（tt_persistent 默认开、时限驱动迭代加深）
    eng = e22.Engine(depth=CAP22, time_limit=TL22, use_book=False,
                     tt_mode='flat', mate_scan=True)
    eng.new_game()
    for i, (board, side, seen) in ours:
        r = run_one(e22, eng, board, side, seen)
        r['ply'] = i
        rec['C'].append(r)
    return rec


def agg(rows, key):
    xs = [r for c in rows for r in c[key]]
    n = len(xs)
    return {'n': n,
            'nodes_total': sum(r['nodes'] for r in xs),
            'seconds_total': round(sum(r['seconds'] for r in xs), 1),
            'depth_mean': round(sum(r['completed_depth'] for r in xs) / n, 2),
            'depth_hist': {d: sum(1 for r in xs if r['completed_depth'] == d)
                           for d in sorted(set(r['completed_depth'] for r in xs))}}


def main():
    si = int(os.environ.get('PROBE_SHARD_INDEX', '0'))
    st = int(os.environ.get('PROBE_SHARD_TOTAL', '1'))
    cases = [c for i, c in enumerate(load_cases()) if i % st == si]
    print(f'shard {si}/{st}: {len(cases)} cases K={K}', flush=True)
    rows = []
    for c in cases:
        rec = run_case(c)
        rows.append(rec)
        a, b = agg([rec], 'A'), agg([rec], 'C')
        print(f"{rec['tag']}: A depth{a['depth_mean']} nodes{a['nodes_total']} "
              f"{a['seconds_total']}s | C depth{b['depth_mean']} "
              f"nodes{b['nodes_total']} {b['seconds_total']}s", flush=True)
    out = {'shard': si, 'of': st, 'cases': rows,
           'aggA': agg(rows, 'A'), 'aggC': agg(rows, 'C')}
    atomic_dump(out, os.path.join(BASE, f'probe-v522-result-shard{si}.json'))
    print('AGG A', out['aggA'], flush=True)
    print('AGG C', out['aggC'], flush=True)


if __name__ == '__main__':
    main()
