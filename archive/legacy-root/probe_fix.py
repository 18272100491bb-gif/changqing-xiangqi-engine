#!/usr/bin/env python3
"""Round28 step1 probe: recursion fix must not change move choices.
15 s4 PONR positions (probe-s4-positions.json), engine_v516 (orig) vs
engine_v516r (fixed), ship config depth6/6.0s use_book=False, red to move.
Output: probe-fix-result.json with per-case picks and match flag.
"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('EVAL_NEW', '')
os.environ.setdefault('EVAL_ABLATE', '')
import engine_v516 as e_orig
import engine_v516r as e_fix
from probe_v516 import board_seen

BASE = os.path.dirname(os.path.abspath(__file__))

def pick(ev, board, seen):
    eng = ev.Engine(depth=6, time_limit=6.0, use_book=False)
    t0 = time.time()
    mv, score = eng.best_move(board[:], 'r', seen=set(seen))
    return {'pick': ev.move_to_uci(mv) if mv else None, 'score': score,
            'seconds': round(time.time() - t0, 2),
            'completed_depth': eng.last_stats.get('completed_depth')}

def main():
    positions = json.load(open(os.path.join(BASE, 'probe-s4-positions.json')))
    out = []
    for pos in positions:
        board, seen = board_seen(e_orig, pos['moves_prefix'])
        r0 = pick(e_orig, board, seen)
        r1 = pick(e_fix, board, seen)
        match = r0['pick'] == r1['pick']
        out.append({'idx': pos['idx'], 'ply': pos['ply'], 'bad': pos['bad'],
                    'orig': r0, 'fix': r1, 'match': match})
        print(f"case {pos['idx']}: orig={r0['pick']} fix={r1['pick']} "
              f"match={match}", flush=True)
    n_match = sum(r['match'] for r in out)
    res = {'n': len(out), 'match': n_match, 'cases': out}
    with open(os.path.join(BASE, 'probe-fix-result.json'), 'w') as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    print(f'PROBE-FIX: {n_match}/{len(out)} identical picks')

if __name__ == '__main__':
    main()
