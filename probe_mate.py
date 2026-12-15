#!/usr/bin/env python3
"""v5.15 探针 ②防杀盲：三局一手送杀局面（第十五轮点名），
mate_scan 开/关时引擎首选是否避开实际着（送杀手）。
blk3#2 ply58 将e9d9 / blk3#31 ply24 马g7e8 / blk2#44 ply56 车h0g0。
用法: python3 probe_mate.py
"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ['EVAL_NEW'] = ''
import engine_v515 as ev

BASE = os.path.dirname(os.path.abspath(__file__))
CASES = [('blk3', 2, 58), ('blk3', 31, 24), ('blk2', 44, 56)]


def board_after(moves):
    b, _ = ev.parse_fen(ev.START_FEN)
    for u in moves:
        f, t = ev.uci_to_move(u)
        b[t] = b[f]; b[f] = None
    return b


def main():
    games = {(g['tag'], g['idx']): g
             for g in json.load(open(os.path.join(BASE, 'review-games-v514.json')))}
    reviews = {}
    for fn in os.listdir(os.path.join(BASE, 'review-data')):
        d = json.load(open(os.path.join(BASE, 'review-data', fn)))
        reviews[(d['tag'], d['idx'])] = d
    out = []
    for tag, idx, ply in CASES:
        g = games[(tag, idx)]
        rev = reviews[(tag, idx)]
        row = next(r for r in rev['our_moves'] if r['ply'] == ply)
        bad, best = row['move'], row['best']
        board = board_after(g['moves'][:ply - 1])
        color = g['our_color']
        rec = {'tag': tag, 'idx': idx, 'ply': ply, 'bad': bad, 'best': best}
        eng = ev.Engine(depth=5, time_limit=None, use_book=False)
        for mv in (bad, best):
            b2 = board_after(g['moves'][:ply - 1] + [mv])
            rec[f'threat_after_{mv}'] = eng._mate_threat(b2, color)
        for scan in (False, True):
            e2 = ev.Engine(depth=5, time_limit=4.0, use_book=False,
                           mate_scan=scan)
            t0 = time.time()
            m, v = e2.best_move(board, color)
            rec[f'scan_{scan}'] = {'move': ev.move_to_uci(m), 'val': v,
                                   'picked_bad': ev.move_to_uci(m) == bad,
                                   'picked_best': ev.move_to_uci(m) == best,
                                   'worst': e2.last_stats.get('mate_scan_worst'),
                                   'seconds': round(time.time() - t0, 2),
                                   'depth': e2.last_stats.get('completed_depth')}
            print(tag, idx, 'scan', scan, rec[f'scan_{scan}'], flush=True)
        out.append(rec)
    json.dump(out, open(os.path.join(BASE, 'probe-mate-result.json'), 'w'),
              ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
