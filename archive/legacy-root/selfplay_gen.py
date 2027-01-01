#!/usr/bin/env python3
"""第三十二轮修正(e)：Pikafish 自对弈局面来源。
双边同 stage4 对手生成器（MultiPV8 depth10 softmax T=120，种子分局），
红方首着四式轮换。40 局，分片 SP_SHARD_INDEX/TOTAL 按局号取模。
落盘 selfplay-game-<idx>.json（moves/result/plies），供抽取+打标。
用法: python3 selfplay_gen.py
"""
import json, math, os, random, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine_v516r as ev
from match_runner import OPENINGS
from run_stage3_v514 import Pika, board_after

BASE = os.path.dirname(os.path.abspath(__file__))
TEMP = 120.0
GAMES = int(os.environ.get('SP_GAMES', '40'))


def atomic_dump(obj, fn):
    tmp = fn + f'.tmp{os.getpid()}'
    with open(tmp, 'w') as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, fn)


class Soft:
    def __init__(self, seed):
        self.rng = random.Random(seed)
        self.pika = Pika(multipv=8)

    def bestmove(self, moves):
        best, score, pv, cand = self.pika.search(moves, 10)
        if len(cand) <= 1:
            return best
        w = [math.exp(-max(0, cand[0][0] - cp) / TEMP) for cp, _ in cand]
        return self.rng.choices([m for _, m in cand], weights=w)[0]

    def close(self):
        self.pika.close()


def play_one(idx):
    fn = os.path.join(BASE, f'selfplay-game-{idx}.json')
    if os.path.exists(fn):
        return
    opening = OPENINGS[idx % len(OPENINGS)]
    red, blk = Soft(77000 + idx * 2), Soft(77000 + idx * 2 + 1)
    moves, seen, no_cap = [], {}, 0
    result, reason = 'draw', '步数上限'
    t0 = time.time()
    try:
        while len(moves) < 240:
            turn = 'r' if len(moves) % 2 == 0 else 'b'
            board = board_after(moves)
            legal = ev.legal_moves(board, turn)
            if not legal:
                result = 'black_win' if turn == 'r' else 'red_win'
                reason = '绝杀' if ev.in_check(board, turn) else '困毙'
                break
            key = ev.to_fen(board, turn)
            seen[key] = seen.get(key, 0) + 1
            if seen[key] >= 3:
                result, reason = 'draw', '三次重复'
                break
            if no_cap >= 60:
                result, reason = 'draw', '60步无吃子'
                break
            if len(moves) == 0:
                uci = opening
            else:
                uci = (red if turn == 'r' else blk).bestmove(moves)
            move = ev.uci_to_move(uci)
            if move not in legal:
                result = 'black_win' if turn == 'r' else 'red_win'
                reason = f'非法着 {uci}'
                break
            cap = board[move[1]]
            no_cap = 0 if cap else no_cap + 1
            moves.append(uci)
    finally:
        red.close(); blk.close()
    g = {'game_index': idx, 'opening': opening, 'our_color': 'sp',
         'result': result, 'reason': reason, 'plies': len(moves),
         'moves': moves, 'seconds': round(time.time() - t0, 1)}
    atomic_dump(g, fn)
    print(f'sp #{idx} {opening}: {result} {reason} {len(moves)}plies {g["seconds"]}s', flush=True)


def main():
    si = int(os.environ.get('SP_SHARD_INDEX', '0'))
    st = int(os.environ.get('SP_SHARD_TOTAL', '1'))
    for idx in range(GAMES):
        if idx % st == si:
            play_one(idx)
    print(f'shard {si}/{st} done', flush=True)


if __name__ == '__main__':
    main()
