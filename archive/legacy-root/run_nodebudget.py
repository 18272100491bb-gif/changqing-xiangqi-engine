#!/usr/bin/env python3
"""第三十三轮行为改变步预筛：固定节点预算对局（约 144k 节点/步，
= 6s × 24k NPS 的旧口径等效量），结果与机器负载无关。
咱引擎（ENGINE_VER 指定，NodeCap 包装：search/qsearch 入口节点数超
NODE_CAP 即抛 TimeoutError，best_move 按既有超时语义取已完成层；
depth 上限 12、time_limit=None、mate_scan 开）vs 阶段4 对手
（MultiPV8 depth10 softmax T=120），OUR_COLOR=r|b，开局四式轮换、
种子与 stage4/black 口径同源（红 20261216+120000+idx、黑
20261216+400000+16000+idx），配对可比。
env: ENGINE_VER、OUR_COLOR（默认 r）、GAMES（默认 30）、NODE_CAP
（默认 144000）、SHARD_INDEX/SHARD_TOTAL、POOL_SIZE（默认 3）。
用法: python3 run_nodebudget.py
"""
import importlib, json, math, os, random, sys, time
from multiprocessing import Pool

VER = os.environ.get('ENGINE_VER', 'v524')
ev = importlib.import_module('engine_' + VER)
from match_runner import OPENINGS, classify  # noqa: E402
import run_stage3_v514 as s3  # noqa: E402

BASE = os.path.dirname(os.path.abspath(__file__))
TEMP = 120.0
COLOR = os.environ.get('OUR_COLOR', 'r')
NODE_CAP = int(os.environ.get('NODE_CAP', '144000'))


def atomic_dump(obj, fn):
    tmp = fn + f'.tmp{os.getpid()}'
    with open(tmp, 'w') as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, fn)


class NodeCapEngine(ev.Engine):
    def search(self, *a, **k):
        if self.nodes > NODE_CAP:
            raise TimeoutError
        return super().search(*a, **k)

    def qsearch(self, *a, **k):
        if self.nodes > NODE_CAP:
            raise TimeoutError
        return super().qsearch(*a, **k)


class Opp:
    def __init__(self, seed):
        self.rng = random.Random(seed)
        self.pika = s3.Pika(multipv=8)

    def bestmove(self, moves):
        best, score, pv, cand = self.pika.search(moves, 10)
        if len(cand) <= 1:
            return best
        w = [math.exp(-max(0, cand[0][0] - cp) / TEMP) for cp, _ in cand]
        return self.rng.choices([m for _, m in cand], weights=w)[0]

    def close(self):
        self.pika.close()


def play_one(idx):
    fn = os.path.join(BASE, f'nb{VER}-{COLOR}-game-{idx}.json')
    if os.path.exists(fn):
        return json.load(open(fn))
    opening = OPENINGS[idx % len(OPENINGS)]
    if COLOR == 'r':
        seed = 20261216 + int(TEMP) * 1000 + idx
    else:
        seed = 20261216 + 4 * 100000 + 16000 + idx
    pika = Opp(seed)
    eng = NodeCapEngine(depth=12, time_limit=None, tt_mode='flat',
                        mate_scan=True, use_book=(COLOR == 'r'))
    moves, seen, no_cap = [], {}, 0
    result, reason = 'draw', '步数上限'
    depths = []
    t0 = time.time()
    try:
        while len(moves) < 240:
            turn = 'r' if len(moves) % 2 == 0 else 'b'
            board = s3.board_after(moves)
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
            if len(moves) == 0 and COLOR == 'b':
                uci = opening
            elif turn == COLOR:
                move, _ = eng.best_move(board, turn, seen=set(seen))
                depths.append(eng.last_stats.get('completed_depth'))
                uci = ev.move_to_uci(move)
            else:
                uci = pika.bestmove(moves)
            move = ev.uci_to_move(uci)
            if move not in legal:
                result = 'black_win' if turn == 'r' else 'red_win'
                reason = f'非法着 {uci}'
                break
            piece, cap = board[move[0]], board[move[1]]
            no_cap = 0 if cap else no_cap + 1
            moves.append(uci)
    finally:
        pika.close()
    our_win = (result == 'red_win') if COLOR == 'r' else (result == 'black_win')
    g = {'game_index': idx, 'opening': opening, 'our_color': COLOR,
         'engine_version': VER, 'node_cap': NODE_CAP, 'temp': TEMP,
         'seed': seed, 'result': result, 'reason': reason,
         'our_win': our_win, 'plies': len(moves), 'moves': moves,
         'depths': depths, 'seconds': round(time.time() - t0, 1)}
    atomic_dump(g, fn)
    print(f'nb {VER} {COLOR} #{idx} {opening}: {result} {reason} '
          f'{g["plies"]}plies {g["seconds"]}s', flush=True)
    return g


if __name__ == '__main__':
    n = int(os.environ.get('GAMES', '30'))
    si = int(os.environ.get('SHARD_INDEX', '0'))
    st = int(os.environ.get('SHARD_TOTAL', '1'))
    idxs = [i for i in range(n) if i % st == si]
    with Pool(int(os.environ.get('POOL_SIZE', '3'))) as pool:
        games = pool.map(play_one, idxs)
    games.sort(key=lambda g: g['game_index'])
    suffix = f'-shard{si}of{st}' if st > 1 else ''
    atomic_dump(games, os.path.join(
        BASE, f'results-nb-{VER}-{COLOR}{suffix}.json'))
    w = sum(g['our_win'] for g in games)
    d = sum(g['result'] == 'draw' for g in games)
    l = len(games) - w - d
    print(f'NB {VER} {COLOR} shard{si}/{st} {len(games)}局 {w}W {d}D {l}L '
          f'score={(w + d / 2) / max(1, len(games)):.1%}', flush=True)
