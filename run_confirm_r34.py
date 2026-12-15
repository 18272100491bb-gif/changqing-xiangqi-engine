#!/usr/bin/env python3
"""第三十四轮确认赛：v5.28 vs v5.16r 大样本 pooled 复核（Sonnet 评审建议）。

问题：第三十三轮 v5.28 升版基于每向 50 局（pooled +12，约 1.8σ），
成色可能含均值回归。本轮每臂红 200 + 黑 200 = 400 局（双臂共 800 局），
对手同为阶段4 模拟（MultiPV8 depth10 softmax，T=120），配对开局+配对种子
（同 idx 两臂面对完全相同的开局与对手 RNG 流）。

预注册判据（动手前定死，不许事后弯）：pooled 得分率差（v5.28 − v5.16r）
为正，且其 95% 置信区间下端不显著为负（下端 ≥ −1 个百分点视为不显著为负，
即 CI 不整体压在 −1 点以下），则确认 v5.28 基线地位；若缩水到不显著
（点估计 ≤0 或 CI 下端 < −1 点），如实记账"确认失败/存疑"，不改判据。

口径（双臂严格同口径，均为各自定版构造）：
- v528：Engine(depth=6, time_limit=6.0, tt_mode='flat', mate_scan=True)
  （tt_persistent 为 engine_v528 默认 True）
- v516r：Engine(depth=6, time_limit=6.0, tt_mode='flat', mate_scan=True)
每局新建实例。注记：第三十三轮执红臂因 run_stage4 未登记 v528，
实际跑的是 depth5/4.0s（记录字段 tt_mode/mate_scan 亦误记为 dict/False，
实际构造为引擎默认 flat/True）——该臂口径弱于对照，本轮已修正并在此留痕。

种子（与前轮同公式，保证配对）：红 seed=20261216+120*1000+idx；
黑 seed=20261216+4*100000+16000+idx。开局 OPENINGS[idx%4] 轮换。
落盘原子写、已落盘跳过（续跑安全）。
env: ENGINE_VER=v528|v516r、COLOR=red|black、GAMES（默认200）、
     SHARD_INDEX/SHARD_TOTAL、POOL_SIZE（默认3）。
用法: python3 run_confirm_r34.py
"""
import importlib, json, math, os, random, time
from multiprocessing import Pool

VER = os.environ.get('ENGINE_VER', 'v528')
COLOR = os.environ.get('COLOR', 'red')
assert VER in ('v528', 'v516r') and COLOR in ('red', 'black')
ev = importlib.import_module('engine_' + VER)
from match_runner import OPENINGS, classify  # noqa: E402
import run_stage3_v514 as s3  # noqa: E402

BASE = os.path.dirname(os.path.abspath(__file__))
TEMP = 120.0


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
    fn = os.path.join(BASE, f'confirm34-{VER}-{COLOR}-game-{idx}.json')
    if os.path.exists(fn):
        return json.load(open(fn))
    opening = OPENINGS[idx % len(OPENINGS)]
    if COLOR == 'red':
        seed = 20261216 + int(TEMP) * 1000 + idx
    else:
        seed = 20261216 + 4 * 100000 + 16000 + idx
    pika = Opp(seed)
    moves, log, seen, no_cap = [], [], {}, 0
    result, reason = 'draw', '步数上限'
    ours = ev.Engine(depth=6, time_limit=6.0, tt_mode='flat', mate_scan=True)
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
            elif turn == ('r' if COLOR == 'red' else 'b'):
                move, _ = ours.best_move(board, turn, seen=set(seen))
                uci = ev.move_to_uci(move)
            else:
                uci = pika.bestmove(moves)
            move = ev.uci_to_move(uci)
            if move not in legal:
                result = 'black_win' if turn == 'r' else 'red_win'
                reason = f'非法着 {uci}'
                break
            piece, cap = board[move[0]], board[move[1]]
            log.append({'ply': len(moves) + 1, 'side': turn, 'move': uci,
                        'piece': piece, 'capture': cap,
                        'our_eval_red_before': ev.evaluate(board),
                        'material_red_before': s3.material(board),
                        'in_check_before': ev.in_check(board, turn),
                        'tags': classify(board, move, turn, len(moves))
                        if turn == ('r' if COLOR == 'red' else 'b') else []})
            no_cap = 0 if cap else no_cap + 1
            moves.append(uci)
    finally:
        pika.close()
    g = {'game_index': idx, 'opening': opening, 'our_color': COLOR, 'stage': 4,
         'temp': TEMP, 'engine_version': VER, 'tt_mode': 'flat',
         'mate_scan': True,
         'tt_persistent': (VER == 'v528'),
         'depth': 6, 'time_limit': 6.0,
         'seed': seed, 'result': result, 'reason': reason,
         'plies': len(moves), 'moves': moves, 'log': log,
         'seconds': round(time.time() - t0, 1)}
    atomic_dump(g, fn)
    print(f"confirm34 {VER} {COLOR} #{idx} {opening}: {result} {reason} "
          f"{g['plies']}plies {g['seconds']}s", flush=True)
    return g


if __name__ == '__main__':
    n = int(os.environ.get('GAMES', '200'))
    si = int(os.environ.get('SHARD_INDEX', '0'))
    st = int(os.environ.get('SHARD_TOTAL', '1'))
    idxs = [i for i in range(n) if i % st == si]
    with Pool(int(os.environ.get('POOL_SIZE', '3'))) as pool:
        games = pool.map(play_one, idxs)
    games.sort(key=lambda g: g['game_index'])
    suffix = f'-shard{si}of{st}' if st > 1 else ''
    atomic_dump(games, os.path.join(
        BASE, f'results-confirm34-{VER}-{COLOR}{suffix}.json'))
    ow = 'red_win' if COLOR == 'red' else 'black_win'
    w = sum(g['result'] == ow for g in games)
    d = sum(g['result'] == 'draw' for g in games)
    l = len(games) - w - d
    print(f'CONFIRM34 {VER} {COLOR} shard{si}/{st} {len(games)}局 '
          f'{w}W {d}D {l}L winrate={w / max(1, len(games)):.1%} '
          f'score={(w + d / 2) / max(1, len(games)):.1%}', flush=True)
