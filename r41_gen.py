#!/usr/bin/env python3
"""第41轮数据线扩量第一批：新默认 C 引擎（拟合+对齐，C臂，指纹 [85393, 37806, 108504]）自对弈局面生成。

设计见 pikafish-training/round40/label-pilot-r40.md 第一节：
- 生成方必须是现行引擎本身（局面分布 = 引擎自己会走到的局面），
  不用皮卡鱼代打；皮卡鱼只在标注环节当教师。
- 开局多样化：首着四式轮换（match_runner.OPENINGS），其后
  GEN_OPEN_PLIES 个半步内用静态评估 softmax 采样（窗口 100cp、
  温度 100，与三十二轮 selfplay_gen 的 T=120 采样同族），
  之后由引擎按 GEN_NODES 节点预算走最佳着。
- 裁定与三十二轮同口径：无合法着判负、三次重复和、60 半步
  无吃子和、240 半步上限和。
- 落盘 label-r41/games/game-<idx>.json（moves/result/plies），
  原子写、可续跑（已存在跳过）。分片 GEN_SHARD_INDEX/TOTAL 按
  局号取模，与全仓分片约定一致。

环境变量：GEN_GAMES（总局数，默认 2000）、GEN_SHARD_INDEX、
GEN_SHARD_TOTAL、GEN_NODES（每步节点预算，默认 100000）、
GEN_OPEN_PLIES（默认 10）、GEN_SEED（默认 202612411，本批固定）。
"""
import json, math, os, random, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine_v516r as ev
import cengine
from match_runner import OPENINGS

BASE = os.path.dirname(os.path.abspath(__file__))
OUTDIR = os.path.join(BASE, os.environ.get('GEN_OUTDIR', 'label-r41/games'))  # 第二批 CI 按分片隔离输出目录
GAMES = int(os.environ.get('GEN_GAMES', '2000'))
NODES = int(os.environ.get('GEN_NODES', '100000'))
OPEN_PLIES = int(os.environ.get('GEN_OPEN_PLIES', '10'))
SEED = int(os.environ.get('GEN_SEED', '202612411'))
TEMP, WINDOW = 100.0, 100


def atomic_dump(obj, fn):
    tmp = fn + f'.tmp{os.getpid()}'
    with open(tmp, 'w') as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, fn)


def mover_score(board, color):
    """静态评估换算为走子方视角（evaluate 为红方视角）。"""
    v = ev.evaluate(board)
    return v if color == 'r' else -v


def sampled_move(board, color, legal, rng):
    """开局段采样：在静态分不低于最优-WINDOW 的着法中 softmax。"""
    scored = []
    for mv in legal:
        cap = board[mv[1]]
        board[mv[1]] = board[mv[0]]
        board[mv[0]] = None
        scored.append((mover_score(board, color), mv))
        board[mv[0]] = board[mv[1]]
        board[mv[1]] = cap
    best = max(s for s, _ in scored)
    cand = [(s, mv) for s, mv in scored if s >= best - WINDOW]
    w = [math.exp(-(best - s) / TEMP) for s, _ in cand]
    return rng.choices([mv for _, mv in cand], weights=w)[0]


def play_one(idx, eng):
    fn = os.path.join(OUTDIR, f'game-{idx}.json')
    if os.path.exists(fn):
        return
    rng = random.Random(SEED + idx)
    opening = OPENINGS[idx % len(OPENINGS)]
    board, _ = ev.parse_fen(ev.START_FEN)
    moves, seen_count, seen_set = [], {}, set()
    no_cap = 0
    result, reason = 'draw', '步数上限'
    t0 = time.time()
    while len(moves) < 240:
        turn = 'r' if len(moves) % 2 == 0 else 'b'
        legal = ev.legal_moves(board, turn)
        if not legal:
            result = 'black_win' if turn == 'r' else 'red_win'
            reason = '绝杀' if ev.in_check(board, turn) else '困毙'
            break
        key = ev.to_fen(board, turn)
        seen_set.add(key)
        seen_count[key] = seen_count.get(key, 0) + 1
        if seen_count[key] >= 3:
            result, reason = 'draw', '三次重复'
            break
        if no_cap >= 60:
            result, reason = 'draw', '60步无吃子'
            break
        if len(moves) == 0:
            mv = ev.uci_to_move(opening)
        elif len(moves) < OPEN_PLIES:
            mv = sampled_move(board, turn, legal, rng)
        else:
            bm, _score = eng.best_move(board, turn, seen=seen_set,
                                       max_nodes=NODES)
            if bm is None:
                result = 'black_win' if turn == 'r' else 'red_win'
                reason = '引擎无着'
                break
            mv = bm
        if mv not in legal:
            result = 'black_win' if turn == 'r' else 'red_win'
            reason = f'非法着 {mv}'
            break
        cap = board[mv[1]]
        no_cap = 0 if cap else no_cap + 1
        board[mv[1]] = board[mv[0]]
        board[mv[0]] = None
        moves.append(ev.move_to_uci(mv))
    g = {'game_index': idx, 'opening': opening, 'our_color': 'sp',
         'result': result, 'reason': reason, 'plies': len(moves),
         'moves': moves, 'gen_nodes': NODES, 'open_plies': OPEN_PLIES,
         'seconds': round(time.time() - t0, 1)}
    atomic_dump(g, fn)
    print(f'gen #{idx} {opening}: {result} {reason} {len(moves)}plies '
          f'{g["seconds"]}s', flush=True)


def main():
    os.makedirs(OUTDIR, exist_ok=True)
    si = int(os.environ.get('GEN_SHARD_INDEX', '0'))
    st = int(os.environ.get('GEN_SHARD_TOTAL', '1'))
    eng = cengine.Engine(depth=99, use_book=False, node_budget=0)
    for idx in range(GAMES):
        if idx % st == si:
            play_one(idx, eng)
    print(f'gen shard {si}/{st} done', flush=True)


if __name__ == '__main__':
    main()
