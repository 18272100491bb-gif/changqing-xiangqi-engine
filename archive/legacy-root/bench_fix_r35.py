#!/usr/bin/env python3
"""第三十五轮修复行为验证：v5.29 vs v5.16r，普查 33 局面协议
（固定 depth=5、每局面新 Engine、全窗直接调 search()，与三十二轮
普查 census.run_suite 同口径）。预期：修复剪枝苏醒 → 节点下降、
触发计数 >0；val/best 变化逐局面如实记录（剪枝改变搜索，允许变化）。
instr35 在同协议下数修复触发次数。
"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('EVAL_NEW', '')
os.environ.setdefault('EVAL_ABLATE', '')
import engine_v516r as base
import engine_v529 as fixed
import instr35_engine as ins
from census import suite

DEPTH = 5


def run(mod, cases):
    rows = []
    for c in cases:
        eng = mod.Engine(depth=DEPTH, time_limit=9999.0, use_book=False,
                         tt_mode='flat', mate_scan=False)
        board = c['board']
        h = mod.zobrist(board, c['side'])
        br = sum(1 for p in board if p is not None and p in 'RNC')
        bb = sum(1 for p in board if p is not None and p in 'rnc')
        t0 = time.time()
        val = eng.search(board[:], c['side'], DEPTH, -mod.INF, mod.INF, 0,
                         h, br, bb)
        ent = eng._tt_probe(h)
        best = mod.move_to_uci(ent[3]) if ent else None
        rows.append({'tag': c['tag'], 'nodes': eng.nodes, 'val': val,
                     'best': best, 'seconds': round(time.time() - t0, 2)})
    return rows


def main():
    cases = suite()
    print(f'suite: {len(cases)} positions, depth {DEPTH}', flush=True)
    rb = run(base, cases)
    rf = run(fixed, cases)
    ins.QS_PRUNE_FIRES[0] = 0
    ri = run(ins, cases)
    assert [r['nodes'] for r in ri] == [r['nodes'] for r in rf], \
        'instr35 nodes != v529 nodes (instrumentation polluted)'
    tb = sum(r['nodes'] for r in rb)
    tf = sum(r['nodes'] for r in rf)
    diffs = [{'tag': a['tag'], 'nodes_base': a['nodes'],
              'nodes_fix': b['nodes'], 'val_base': a['val'],
              'val_fix': b['val'], 'best_base': a['best'],
              'best_fix': b['best']}
             for a, b in zip(rb, rf)
             if a['nodes'] != b['nodes'] or a['val'] != b['val']
             or a['best'] != b['best']]
    out = {'depth': DEPTH, 'positions': len(cases),
           'nodes_base': tb, 'nodes_fix': tf,
           'node_delta_pct': round((tf - tb) / tb * 100, 2),
           'prune_fires_instr': ins.QS_PRUNE_FIRES[0],
           'positions_changed': len(diffs), 'diffs': diffs,
           'rows_base': rb, 'rows_fix': rf}
    print(json.dumps({k: out[k] for k in
                      ('depth', 'positions', 'nodes_base', 'nodes_fix',
                       'node_delta_pct', 'prune_fires_instr',
                       'positions_changed')}, ensure_ascii=False))
    with open('bench-fix-r35-result.json', 'w') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
