#!/usr/bin/env python3
"""第十五轮复盘：v5.14 执黑验证 12 局败局（全被绝杀）+ 执红 2 局败局（valuable-losses）逐手 depth16 复盘。
链式漏损：E[i]=走完 i 手后局面红方视角 cp（mate 折算 ±(10000-10*|mate|)）。
咱方漏损 = 走前咱视角分 - 走后咱视角分。大漏（>150cp）depth20 复核：走前局面、走实际着后、走正招后各一搜。
逐局落盘 review-black-v514-<tag>-game-<idx>.json，可断点续跑。单进程，Hash 32。
"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from run_stage3_v514 import Pika
import engine_v514 as ev

BASE = os.path.dirname(os.path.abspath(__file__))
DEPTH, RECHECK, BIG = 16, 20, 150

def load_games():
    games = json.load(open(os.path.join(BASE, 'review-games-v514.json')))
    si = int(os.environ.get('REVIEW_SHARD_INDEX', '0'))
    st = int(os.environ.get('REVIEW_SHARD_TOTAL', '1'))
    return [g for i, g in enumerate(games) if i % st == si]

def to_red(score, side_to_move):
    v = score['value']
    cp = (10000 - 10*abs(v)) * (1 if v > 0 else -1) if score['type'] == 'mate' else v
    return cp if side_to_move == 'r' else -cp

def piece_at(moves_prefix, uci):
    board, _ = ev.parse_fen(ev.START_FEN)
    for m in moves_prefix:
        mv = ev.uci_to_move(m)
        board[mv[1]] = board[mv[0]]; board[mv[0]] = None
    mv = ev.uci_to_move(uci)
    return board[mv[0]], board[mv[1]]

def term_red(side_to_move):
    return 10000 if side_to_move == 'b' else -10000

def review_one(pk, g):
    moves = g['moves']; n = len(moves)
    evals, bests = [], []
    for i in range(n + 1):
        side = 'r' if i % 2 == 0 else 'b'
        best, score, pv, _ = pk.search(moves[:i], DEPTH)
        if score is None:  # 终局：轮走方被绝杀/困毙
            evals.append(10000 if side == 'b' else -10000)
        else:
            evals.append(to_red(score, side))
        bests.append(best)
    our = g['our_color']
    rows = []
    for i, m in enumerate(moves):
        side = 'r' if i % 2 == 0 else 'b'
        if side != our: continue
        sign = 1 if our == 'r' else -1
        leak = sign * (evals[i] - evals[i+1])
        lg = g['log'][i] if i < len(g['log']) else {}
        rows.append({'ply': i + 1, 'move_no': i // 2 + 1, 'move': m,
                     'piece': lg.get('piece'), 'capture': lg.get('capture'),
                     'in_check_before': lg.get('in_check_before'),
                     'our_eval_red_before': lg.get('our_eval_red_before'),
                     'eval_red_before': evals[i], 'eval_red_after': evals[i+1],
                     'leak': leak, 'best': bests[i], 'pv': None})
    # depth20 复核大漏（每局最多 4 手，按漏损降序）
    big = sorted([r for r in rows if r['leak'] > BIG], key=lambda r: -r['leak'])[:4]
    for r in big:
        i = r['ply'] - 1
        b20, s20, pv20, _ = pk.search(moves[:i], RECHECK)
        sign = 1 if our == 'r' else -1
        side_next = 'b' if our == 'r' else 'r'
        _, s_act, _, _ = pk.search(moves[:i+1], RECHECK)
        e_act = term_red(side_next) if s_act is None else to_red(s_act, side_next)
        _, s_best, _, _ = pk.search(moves[:i] + [b20], RECHECK)
        e_best = term_red(side_next) if s_best is None else to_red(s_best, side_next)
        r['recheck'] = {'best20': b20, 'pv20': pv20[:6],
                        'eval20_before_red': to_red(s20, our),
                        'leak20_actual': sign * (to_red(s20, our) - e_act),
                        'gain20_best_vs_actual': sign * (e_best - e_act)}
        bp, bc = piece_at(moves[:i], b20)
        r['best_piece'] = bp; r['best_capture'] = bc
    return {'tag': g['tag'], 'idx': g['idx'], 'our_color': our, 'opening': g['opening'],
            'plies': n, 'result': g['result'], 'evals_red': evals, 'our_moves': rows}

def main():
    games = load_games()
    pk = Pika()
    try:
        for g in games:
            out = os.path.join(BASE, f"review-black-v514-{g['tag']}-game-{g['idx']}.json")
            if os.path.exists(out):
                print('skip', out, flush=True); continue
            t = time.time()
            rec = review_one(pk, g)
            json.dump(rec, open(out, 'w'), ensure_ascii=False)
            top = sorted(rec['our_moves'], key=lambda r: -r['leak'])[:3]
            print(f"done {g['tag']} #{g['idx']} plies={g['plies']} {time.time()-t:.0f}s top leaks:",
                  [(r['ply'], r['move'], r['leak']) for r in top], flush=True)
    finally:
        pk.close()

if __name__ == '__main__':
    main()
