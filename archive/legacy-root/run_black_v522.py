#!/usr/bin/env python3
"""v5.22 执黑验证（第三十一轮）：v5.22 = v5.21 + 时限驱动迭代加深。
与同轮 v5.16r 对照（run_black_v516r.py）同场对照：种子公式、对手
（红方 MultiPV8 depth10 softmax，lv4 T=120）、开局四式轮换全一致，
咱执黑 v5.22（engine_v522：深度上限 12/时限 6s 驱动、软停 58%、
预算72%、复核原子回退、mate_scan 改型、flat TT + tt_persistent
整局保留+代际老化）。depth 字段记上限 12（实际停层由时限决定）。
逐盘原子落盘（tmp+os.replace），已落盘跳过（续跑安全）。
用法: python3 run_black_v522.py [3|4|all]
env: GAMES_PER_LEVEL（默认50）、SHARD_INDEX/SHARD_TOTAL、POOL_SIZE（默认3）
"""
import json, math, os, random, sys, time
from multiprocessing import Pool
import engine_v522 as ev
from match_runner import OPENINGS, classify
from run_stage3_v514 import Pika, board_after, material

BASE = os.path.dirname(os.path.abspath(__file__))
TEMP = {3: 170.0, 4: 120.0}


def atomic_dump(obj, fn):
    tmp = fn + f'.tmp{os.getpid()}'
    with open(tmp, 'w') as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, fn)


class Opp:
    def __init__(self, level, seed):
        self.level = level
        self.rng = random.Random(seed)
        self.pika = Pika(multipv=8)

    def bestmove(self, moves):
        best, score, pv, cand = self.pika.search(moves, 10)
        if len(cand) <= 1:
            return best
        w = [math.exp(-max(0, cand[0][0] - cp) / TEMP[self.level]) for cp, _ in cand]
        return self.rng.choices([m for _, m in cand], weights=w)[0]

    def close(self):
        self.pika.close()


def play_one(arg):
    level, idx = arg
    fn = os.path.join(BASE, f'blk{level}v522-game-{idx}.json')
    if os.path.exists(fn):
        return json.load(open(fn))
    opening = OPENINGS[idx % len(OPENINGS)]
    seed = 20261216 + level * 100000 + 16000 + idx
    pika = Opp(level, seed)
    moves, log, seen, no_cap = [], [], {}, 0
    result, reason = 'draw', '步数上限'
    black = ev.Engine(depth=12, time_limit=6.0, tt_mode='flat', mate_scan=True,
                      tt_persistent=True)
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
            elif turn == 'r':
                uci = pika.bestmove(moves)
            else:
                move, _ = black.best_move(board, 'b', seen=set(seen))
                uci = ev.move_to_uci(move)
            move = ev.uci_to_move(uci)
            if move not in legal:
                result = 'black_win' if turn == 'r' else 'red_win'
                reason = f'非法着 {uci}'
                break
            piece, cap = board[move[0]], board[move[1]]
            log.append({'ply': len(moves) + 1, 'side': turn, 'move': uci, 'piece': piece,
                        'capture': cap, 'our_eval_red_before': ev.evaluate(board),
                        'material_red_before': material(board),
                        'in_check_before': ev.in_check(board, turn),
                        'tags': classify(board, move, turn, len(moves)) if turn == 'b' else []})
            no_cap = 0 if cap else no_cap + 1
            moves.append(uci)
    finally:
        pika.close()
    g = {'game_index': idx, 'opening': opening, 'our_color': 'black', 'skill_level': level,
         'temp': TEMP[level], 'engine_version': 'v5.22', 'tt_mode': 'flat', 'mate_scan': True,
         'tt_persistent': True,
         'depth': 12, 'time_limit': 6.0,
         'seed': seed, 'result': result, 'reason': reason,
         'plies': len(moves), 'moves': moves, 'log': log,
         'seconds': round(time.time() - t0, 1)}
    atomic_dump(g, fn)
    print(f"blk{level} v522 #{idx} {opening}: {result} {reason} {g['plies']}plies {g['seconds']}s", flush=True)
    return g


def run_level(level):
    n = int(os.environ.get('GAMES_PER_LEVEL', '50'))
    si = int(os.environ.get('SHARD_INDEX', '0'))
    st = int(os.environ.get('SHARD_TOTAL', '1'))
    idxs = [i for i in range(n) if i % st == si]
    with Pool(int(os.environ.get('POOL_SIZE', '3'))) as pool:
        games = pool.map(play_one, [(level, i) for i in idxs])
    games.sort(key=lambda g: g['game_index'])
    suffix = f'-shard{si}of{st}' if st > 1 else ''
    atomic_dump(games, os.path.join(BASE, f'results-blk{level}-v522{suffix}.json'))
    w = sum(g['result'] == 'black_win' for g in games)
    d = sum(g['result'] == 'draw' for g in games)
    l = sum(g['result'] == 'red_win' for g in games)
    print(f'BLK{level} v522 shard{si}/{st} {len(games)}局 {w}W {d}D {l}L '
          f'winrate={w / max(1, len(games)):.1%} score={(w + d / 2) / max(1, len(games)):.1%}', flush=True)


if __name__ == '__main__':
    mode = sys.argv[1] if len(sys.argv) > 1 else 'all'
    levels = [3, 4] if mode == 'all' else [int(mode)]
    for lv in levels:
        run_level(lv)
