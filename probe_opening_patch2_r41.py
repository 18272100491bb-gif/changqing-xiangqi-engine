#!/usr/bin/env python3
"""R41 第二轮(一手补丁)防绕过+开关完整性检验。
判据(先写死): 深炮 48 局面补丁零命中且开/关逐值一致; 四开局正对照里
只有 g3g4 须命中 h7g7, h2e2/b2e2/c3c4 开/关须逐值一致(砍掉的两手不许
残留)。关着等于新默认本体另由本地对 f4d3b4e 本体的冒烟+代码 diff 验。"""
import json, sys, time
from multiprocessing import Pool
import cengine

KW = dict(depth=99, time_limit=None, tt_mode='flat', mate_scan=True,
          use_book=True, node_budget=6049792, tmfix=True, qsfix=True,
          lazyeval=False)
OPENINGS = [
    ('g3g4', 'rnbakabnr/9/1c5c1/p1p1p1p1p/9/6P2/P1P1P3P/1C5C1/9/RNBAKABNR b', 'h7g7'),
    ('b2e2', 'rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/4C2C1/9/RNBAKABNR b', None),
    ('h2e2', 'rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C2C4/9/RNBAKABNR b', None),
    ('c3c4', 'rnbakabnr/9/1c5c1/p1p1p1p1p/9/2P6/P3P1P1P/1C5C1/9/RNBAKABNR b', None),
]

def run_one(args):
    fen, color = args
    out = {}
    for tag, patch in (('off', False), ('on', True)):
        board, turn = cengine.parse_fen(fen)
        e = cengine.Engine(opening_patch=patch, **KW)
        m, score = e.best_move(board, turn, max_nodes=6049792)
        st = e.last_stats
        out[tag] = {'move': cengine.move_to_uci(m), 'score': score,
                    'nodes': st['nodes'], 'book': bool(st['book']),
                    'patch_hit': bool(st.get('opening_patch')),
                    'completed_depth': st['completed_depth']}
    out['identical'] = all(out['off'][k] == out['on'][k]
                           for k in ('move', 'score', 'nodes', 'completed_depth'))
    return out

if __name__ == '__main__':
    t0 = time.time()
    spec = json.load(open('deep_cannon_set_r41.json'))
    positions = spec['positions']
    with Pool(4) as p:
        results = p.map(run_one, [(x['fen'], 'b') for x in positions])
        op_results = p.map(run_one, [(fen, 'b') for _, fen, _ in OPENINGS])
    rows = []
    for x, r in zip(positions, results):
        rows.append({**{k: x[k] for k in ('game', 'opening', 'ply', 'fen',
                                          'deep_cannon_moves', 'played_in_game')}, **r})
    op_rows = [{'opening': op, 'expected_patch': want, **r}
               for (op, _, want), r in zip(OPENINGS, op_results)]
    summary = {
        'n': len(rows),
        'patch_hits': sum(r['on']['patch_hit'] for r in rows),
        'book_hits_on': sum(r['on']['book'] for r in rows),
        'identical': sum(r['identical'] for r in rows),
        'chose_deep_cannon': sum(r['off']['move'] in r['deep_cannon_moves'] for r in rows),
        'definition': spec['definition'],
        'seconds': round(time.time()-t0, 1)}
    ok = (summary['patch_hits'] == 0 and summary['identical'] == len(rows)
          and all(r['on']['move'] == r['expected_patch'] and r['on']['patch_hit']
                  for r in op_rows if r['expected_patch'])
          and all(r['identical'] for r in op_rows if not r['expected_patch']))
    json.dump({'summary': summary, 'passed': ok, 'positions': rows,
               'opening_controls': op_rows},
              open('opening-patch2-probe-r41.json', 'w'), indent=1, ensure_ascii=False)
    print(json.dumps(summary, ensure_ascii=False))
    print('opening controls:', [(r['opening'], r['off']['move'], r['on']['move']) for r in op_rows])
    print('PASSED' if ok else 'FAILED')
    sys.exit(0 if ok else 6)
