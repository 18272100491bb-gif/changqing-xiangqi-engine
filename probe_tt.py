#!/usr/bin/env python3
"""v5.15 ⑤TT 定长化探针：固定局面集，dict 版 vs flat 版同深度（无时限）
对比最佳着/分数一致率、节点、耗时、TT 实际规模与内存封顶。
用法: python3 probe_tt.py [depth] [n_games]
"""
import json, os, resource, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ['EVAL_NEW'] = ''
import engine_v515 as ev

BASE = os.path.dirname(os.path.abspath(__file__))
DEPTH = int(sys.argv[1]) if len(sys.argv) > 1 else 5


def board_after(moves):
    b, _ = ev.parse_fen(ev.START_FEN)
    for u in moves:
        f, t = ev.uci_to_move(u)
        b[t] = b[f]; b[f] = None
    return b


def main():
    games = json.load(open(os.path.join(BASE, 'review-games-v514.json')))[:8]
    positions = []
    for g in games:
        for p in (24, 48, 72):
            if p < len(g['moves']):
                positions.append((board_after(g['moves'][:p]),
                                  'r' if p % 2 == 0 else 'b',
                                  f"{g['tag']}#{g['idx']}@{p}"))
    print('positions', len(positions), 'depth', DEPTH, flush=True)
    rows = []
    for board, color, name in positions:
        rec = {'pos': name}
        for mode in ('dict', 'flat'):
            eng = ev.Engine(depth=DEPTH, time_limit=None, use_book=False,
                            tt_mode=mode)
            t0 = time.time()
            m, v = eng.best_move(board, color)
            rec[mode] = {'move': ev.move_to_uci(m), 'val': v,
                         'nodes': eng.nodes,
                         'tt_size': eng.last_stats['tt_size'],
                         'seconds': round(time.time() - t0, 2),
                         'rss_mb': round(resource.getrusage(
                             resource.RUSAGE_SELF).ru_maxrss / 1024)}
        rec['agree'] = rec['dict']['move'] == rec['flat']['move']
        rec['val_diff'] = rec['flat']['val'] - rec['dict']['val']
        rows.append(rec)
        print(name, rec, flush=True)
    agree = sum(r['agree'] for r in rows)
    print(f"agreement {agree}/{len(rows)}")
    print('dict tt_size max', max(r['dict']['tt_size'] for r in rows),
          'flat tt_count max', max(r['flat']['tt_size'] for r in rows))
    print('dict nodes total', sum(r['dict']['nodes'] for r in rows),
          'flat nodes total', sum(r['flat']['nodes'] for r in rows))
    print('dict seconds', sum(r['dict']['seconds'] for r in rows),
          'flat seconds', sum(r['flat']['seconds'] for r in rows))
    json.dump(rows, open(os.path.join(BASE, 'probe-tt-result.json'), 'w'),
              ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
