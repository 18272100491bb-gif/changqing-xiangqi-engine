#!/usr/bin/env python3
"""阶段4 验证：咱执红 vs 阶段4 模拟对手（MultiPV8 depth10 softmax，温度 T 由 env 定）。
口径沿用阶段2/3：T=220≈Elo1530、T=170≈Elo1650；阶段4 T 由校准轮定死后全轮不变。
env: ENGINE_VER=v514|v515|v516|v517|v518|v519|v520|v516r|v516b|v516c|v521|v522|v523（默认 v515）、TEMP（默认 120）、GAMES（默认 50）、
     SHARD_INDEX/SHARD_TOTAL、POOL_SIZE（默认 3）、TT_MODE=dict|flat、MATE_SCAN=0|1、
     EVAL_NEW（透传给 engine 的新项开关，最终配置在工作流里定死）、
     DEPTH/TIME_LIMIT（咱搜索口径：v517/v518/v519 默认 6/8.0、v516 默认 6/6.0，其余默认 5/4.0）。
落盘：逐局文件 + 分片汇总都用 tmp+os.replace 原子写（修上轮并发写坏毛病）；
已落盘的局跳过（续跑安全）。
用法: python3 run_stage4.py
"""
import importlib, json, math, os, random, sys, time
from multiprocessing import Pool

VER = os.environ.get('ENGINE_VER', 'v515')
ev = importlib.import_module('engine_' + VER)
from match_runner import OPENINGS, classify  # noqa: E402
import run_stage3_v514 as s3  # noqa: E402  复用 Pika/board_after/material

BASE = os.path.dirname(os.path.abspath(__file__))
TEMP = float(os.environ.get('TEMP', '120'))
TT_MODE = os.environ.get('TT_MODE', 'flat')
MATE_SCAN = os.environ.get('MATE_SCAN', '1') == '1'


def atomic_dump(obj, fn):
    tmp = fn + f'.tmp{os.getpid()}'
    with open(tmp, 'w') as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, fn)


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
    fn = os.path.join(BASE, f's4{VER}-game-{idx}.json')
    if os.path.exists(fn):
        return json.load(open(fn))
    opening = OPENINGS[idx % len(OPENINGS)]
    seed = 20261216 + int(TEMP) * 1000 + idx
    pika = Opp(seed)
    moves, log, seen, no_cap = [], [], {}, 0
    result, reason = 'draw', '步数上限'
    kw = {}
    if VER in ('v515', 'v516', 'v517', 'v518', 'v519', 'v520',
               'v516r', 'v516b', 'v516c', 'v521', 'v522', 'v523'):
        kw = {'tt_mode': TT_MODE, 'mate_scan': MATE_SCAN}
    if VER in ('v521', 'v522'):
        kw['tt_persistent'] = True  # v5.21 起：TT 跨步保留（v522 默认已开）
    depth = int(os.environ.get('DEPTH',
                                '12' if VER == 'v522' else
                                '6' if VER in ('v516', 'v517', 'v518', 'v519', 'v520',
                                               'v516r', 'v516b', 'v516c', 'v521', 'v523') else '5'))
    tl = float(os.environ.get('TIME_LIMIT',
                              '8.0' if VER in ('v517', 'v518', 'v519', 'v520') else
                              '10.0' if VER == 'v516c' else
                              '6.0' if VER in ('v516', 'v516r', 'v516b', 'v521', 'v522', 'v523') else '4.0'))
    red = ev.Engine(depth=depth, time_limit=tl, **kw)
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
            if len(moves) == 0:
                uci = opening
            elif turn == 'b':
                uci = pika.bestmove(moves)
            else:
                move, _ = red.best_move(board, 'r', seen=set(seen))
                uci = ev.move_to_uci(move)
            move = ev.uci_to_move(uci)
            if move not in legal:
                result = 'black_win' if turn == 'r' else 'red_win'
                reason = f'非法着 {uci}'
                break
            piece, cap = board[move[0]], board[move[1]]
            log.append({'ply': len(moves) + 1, 'side': turn, 'move': uci, 'piece': piece,
                        'capture': cap, 'our_eval_red_before': ev.evaluate(board),
                        'material_red_before': s3.material(board),
                        'in_check_before': ev.in_check(board, turn),
                        'tags': classify(board, move, turn, len(moves)) if turn == 'r' else []})
            no_cap = 0 if cap else no_cap + 1
            moves.append(uci)
    finally:
        pika.close()
    g = {'game_index': idx, 'opening': opening, 'our_color': 'red', 'stage': 4,
         'temp': TEMP, 'engine_version': VER, 'tt_mode': TT_MODE if VER in ('v515', 'v516', 'v517', 'v518', 'v519', 'v520', 'v516r', 'v516b', 'v516c', 'v521', 'v522', 'v523') else 'dict',
         'mate_scan': MATE_SCAN if VER in ('v515', 'v516', 'v518', 'v519', 'v520', 'v516r', 'v516b', 'v516c', 'v521', 'v522', 'v523') else False,
         'tt_persistent': VER in ('v521', 'v522'),
         'depth': depth, 'time_limit': tl,
         'seed': seed, 'result': result, 'reason': reason,
         'plies': len(moves), 'moves': moves, 'log': log,
         'seconds': round(time.time() - t0, 1)}
    atomic_dump(g, fn)
    print(f"s4 {VER} T{TEMP:g} #{idx} {opening}: {result} {reason} {g['plies']}plies {g['seconds']}s", flush=True)
    return g


if __name__ == '__main__':
    n = int(os.environ.get('GAMES', '50'))
    si = int(os.environ.get('SHARD_INDEX', '0'))
    st = int(os.environ.get('SHARD_TOTAL', '1'))
    idxs = [i for i in range(n) if i % st == si]
    with Pool(int(os.environ.get('POOL_SIZE', '3'))) as pool:
        games = pool.map(play_one, idxs)
    games.sort(key=lambda g: g['game_index'])
    suffix = f'-shard{si}of{st}' if st > 1 else ''
    atomic_dump(games, os.path.join(BASE, f'results-s4-{VER}-T{int(TEMP)}{suffix}.json'))
    w = sum(g['result'] == 'red_win' for g in games)
    d = sum(g['result'] == 'draw' for g in games)
    l = sum(g['result'] == 'black_win' for g in games)
    print(f'S4 {VER} T{TEMP:g} shard{si}/{st} {len(games)}局 {w}W {d}D {l}L '
          f'winrate={w / max(1, len(games)):.1%} score={(w + d / 2) / max(1, len(games)):.1%}', flush=True)
