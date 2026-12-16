#!/usr/bin/env python3
"""第三十七轮线 1：阶段 5 败局分流（预注册见 round37-prereg.md）。

对 41 局负局逐局：沿棋谱用 Pikafish depth 16 求每局面评估（行棋方
视角，mate 记 ±28000），定位我方首个摆动 ≥150cp 的决定性着法（无
超阈取最大摆动、标 gradual）；用 C 基线版 24 秒重搜该局面：
- 重搜异着且 PF 边距 ≥100cp → 搜索受限；
- 否则所选着法距 PF 首选 ≤50cp（平局平台内）→ 根部选招；
- 否则 → 评估，局面入新标注集候选。
用法: python3 triage37.py GAME_JSON [GAME_JSON ...]
输入为 round36/stage5 的单局棋谱 JSON；输出 triage37-<局名>.json。
"""
import json, os, subprocess, sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.environ.setdefault('EVAL_NEW', '')
os.environ.setdefault('EVAL_ABLATE', '')
import engine_v516r as ev
import cengine as ce
import run_stage3_v514 as s3

SWING = 150
FLIP_MARGIN = 100
PLATFORM = 50
RESEARCH_TL = 24.0

PF_BIN = os.path.join(BASE, 'Pikafish', 'src', 'pikafish')


class PF:
    def __init__(self):
        self.p = subprocess.Popen([PF_BIN], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True,
                                  bufsize=1,
                                  cwd=os.path.join(BASE, 'Pikafish', 'src'))
        self.send('uci')
        self.wait('uciok')
        self.send('setoption name Threads value 1')
        self.send('setoption name Hash value 128')
        self.send('isready')
        self.wait('readyok')

    def send(self, s):
        self.p.stdin.write(s + '\n')
        self.p.stdin.flush()

    def wait(self, token):
        while True:
            line = self.p.stdout.readline()
            if not line:
                raise RuntimeError('pikafish exited')
            if token in line:
                return

    def eval16(self, fen):
        """返回 (行棋方视角评估, PF 首选着法 uci)。"""
        self.send(f'position fen {fen}')
        self.send('go depth 16')
        score, best = None, None
        while True:
            line = self.p.stdout.readline()
            if not line:
                raise RuntimeError('pikafish exited')
            parts = line.split()
            if 'score' in parts:
                i = parts.index('score')
                kind, val = parts[i + 1], int(parts[i + 2])
                if kind == 'cp':
                    score = max(-29000, min(29000, val))
                elif val > 0:
                    score = 28000
                else:
                    # mate <= 0：行棋方被将死（含 mate 0），记满格负值
                    score = -28000
            if line.startswith('bestmove'):
                best = parts[1] if parts[1] != '(none)' else None
                break
        return score, best

    def close(self):
        try:
            self.send('quit')
        except Exception:
            pass


def board_fen(moves, j):
    b = s3.board_after(moves[:j])
    turn = 'r' if j % 2 == 0 else 'b'
    return b, ev.to_fen(b, turn)


def triage(path, pf):
    g = json.load(open(path))
    moves = g['moves']
    our = 'r' if g['our_color'] == 'red' else 'b'
    n = len(moves)
    fens, boards = [], []
    for j in range(n + 1):
        b, fen = board_fen(moves, j)
        boards.append(b)
        fens.append(fen)
    # 轨迹评估：逐局面推进，命中决定性着法即停。
    V = {}
    pf_best = {}
    decisive = None
    swings = {}
    j = 0
    while j < n:
        if j not in V:
            V[j], pf_best[j] = pf.eval16(fens[j])
        if j + 1 not in V:
            V[j + 1], pf_best[j + 1] = pf.eval16(fens[j + 1])
        turn = 'r' if j % 2 == 0 else 'b'
        if turn == our:
            swing = V[j] + V[j + 1]  # E_before - E_after（我方视角）
            swings[j] = swing
            if swing >= SWING:
                decisive = j
                break
        j += 1
    gradual = False
    if decisive is None:
        decisive = max(swings, key=lambda k: swings[k])
        gradual = True
    j = decisive
    chosen = moves[j]
    eval_after_chosen = -V[j + 1]
    best = pf_best[j]
    # PF 首选的 eval-after
    if best == chosen:
        eval_after_best = eval_after_chosen
    else:
        bm = ev.uci_to_move(best)
        b2 = list(boards[j])
        piece, cap = b2[bm[0]], b2[bm[1]]
        b2[bm[1]] = piece
        b2[bm[0]] = None
        fen_child = ev.to_fen(b2, 'b' if our == 'r' else 'r')
        v_child, _ = pf.eval16(fen_child)
        eval_after_best = -v_child
    # C 基线 24 秒重搜（seen 按运行器口径：截至该局面的全部局面键）
    seen = set(fens[:j + 1])
    eng = ce.Engine(depth=99, time_limit=RESEARCH_TL, use_book=False,
                    tt_mode='flat', mate_scan=True)
    mv, _score = eng.best_move(list(boards[j]), our, seen=seen)
    alt = ev.move_to_uci(mv) if mv else None
    flip = False
    eval_after_alt = None
    margin = None
    if alt and alt != chosen:
        am = ev.uci_to_move(alt)
        b3 = list(boards[j])
        piece, cap = b3[am[0]], b3[am[1]]
        b3[am[1]] = piece
        b3[am[0]] = None
        fen_alt = ev.to_fen(b3, 'b' if our == 'r' else 'r')
        v_alt, _ = pf.eval16(fen_alt)
        eval_after_alt = -v_alt
        margin = eval_after_alt - eval_after_chosen
        flip = margin >= FLIP_MARGIN
    if flip:
        bucket = 'search'
    elif eval_after_best - eval_after_chosen <= PLATFORM:
        bucket = 'root'
    else:
        bucket = 'eval'
    out = {'game_file': os.path.basename(path),
           'our_color': g['our_color'], 'result': g['result'],
           'opening': g['opening'], 'plies': n,
           'decisive_ply': j + 1, 'decisive_move': chosen,
           'swing': swings[j], 'gradual': gradual,
           'eval_before': V[j], 'eval_after_chosen': eval_after_chosen,
           'pf_best': best, 'eval_after_best': eval_after_best,
           'research_move': alt, 'research_depth':
               eng.last_stats['completed_depth'],
           'eval_after_alt': eval_after_alt, 'flip_margin': margin,
           'bucket': bucket, 'fen': fens[j]}
    fn = os.path.join(BASE, 'triage37-' + os.path.basename(path))
    with open(fn, 'w') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(f"{out['game_file']}: ply{j + 1} {chosen} swing={swings[j]} "
          f"bucket={bucket} gradual={gradual}", flush=True)
    return out


def main():
    paths = sys.argv[1:]
    pf = PF()
    try:
        for p in paths:
            triage(p, pf)
    finally:
        pf.close()


if __name__ == '__main__':
    main()
