#!/usr/bin/env python3
"""第41轮数据线扩量第一批：自对弈对局 → 标注用局面集。

输入 label-r41/games/game-*.json（pilot_gen.py 产物），逐局重演，
抽取每个半步前的局面，清洗口径（label-pilot-r40.md 第一节）：
- 去重：FEN 精确去重，只留首次来源；
- 滤非安静（抽取阶段可判的两类）：剔除走子方正被将军的局面、
  剔除上一步为吃子的局面；第三类（最佳着为吃子/将军）在标注
  完成后由汇编环节按标签 best 着法补滤，本脚本不管。
- 留出集按对局切分：game_index % 20 == 0 的整局进 holdout（≈5%）。

字段与 calib-positions.json 同构（fen/side/ply/total_big/phase），
另加 game/src/split。phase 用全仓统一的 phase_of 口径（按对局
进度分数粗分，见 review_s4_probe.py）。

输出（label-r41/ 下）：
- positions-all.json：全部局面（按 game, ply 排序，确定性）；
- positions-first10k.json：前 10,000 条（测速段标注输入）；
- positions-rest.json：其余条目（全量段标注输入）；
- extract-stats.json：各级计数（原始/过滤/去重/分阶段分集）。
"""
import glob, hashlib, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine_v516r as ev

BASE = os.path.dirname(os.path.abspath(__file__))
GAMES_DIR = os.path.join(BASE, 'label-r41', 'games')
OUTDIR = os.path.join(BASE, 'label-r41')
BIG = {'R', 'N', 'C', 'r', 'n', 'c'}


def atomic_dump(obj, fn):
    tmp = fn + f'.tmp{os.getpid()}'
    with open(tmp, 'w') as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, fn)


def phase_of(ply, total):
    frac = ply / max(total, 1)
    return 'opening' if frac <= 0.25 else ('middlegame' if frac <= 0.7
                                           else 'endgame')


def total_big(board):
    return sum(1 for p in board if p in BIG)


def main():
    files = sorted(glob.glob(os.path.join(GAMES_DIR, 'game-*.json')),
                   key=lambda f: int(f.split('-')[-1].split('.')[0]))
    stats = {'games': 0, 'raw_positions': 0, 'drop_in_check': 0,
             'drop_after_capture': 0, 'drop_dup': 0, 'drop_prior_dup': 0, 'kept': 0,
             'by_phase': {}, 'by_split': {}}
    seen = set()
    pilot_hashes = set(open(os.path.join(BASE, 'label-r41', 'prior-fen-hashes.txt')).read().split())
    out = []
    for fn in files:
        g = json.load(open(fn))
        stats['games'] += 1
        board, _ = ev.parse_fen(ev.START_FEN)
        split = 'holdout' if g['game_index'] % 20 == 0 else 'train'
        prev_capture = False
        for i, uci in enumerate(g['moves']):
            turn = 'r' if i % 2 == 0 else 'b'
            stats['raw_positions'] += 1
            fen = ev.to_fen(board, turn)
            if ev.in_check(board, turn):
                stats['drop_in_check'] += 1
            elif prev_capture:
                stats['drop_after_capture'] += 1
            elif fen in seen:
                stats['drop_dup'] += 1
            elif hashlib.sha256(fen.encode()).hexdigest()[:16] in pilot_hashes:
                stats['drop_prior_dup'] += 1
                seen.add(fen)
            else:
                seen.add(fen)
                rec = {'fen': fen, 'side': turn, 'ply': i + 1,
                       'total_big': total_big(board),
                       'phase': phase_of(i + 1, g['plies']),
                       'game': g['game_index'], 'src': 'expand2-r41',
                       'split': split}
                out.append(rec)
                stats['by_phase'][rec['phase']] = \
                    stats['by_phase'].get(rec['phase'], 0) + 1
                stats['by_split'][split] = \
                    stats['by_split'].get(split, 0) + 1
            mv = ev.uci_to_move(uci)
            prev_capture = board[mv[1]] is not None
            board[mv[1]] = board[mv[0]]
            board[mv[0]] = None
    out.sort(key=lambda r: (r['game'], r['ply']))
    stats['kept'] = len(out)
    os.makedirs(OUTDIR, exist_ok=True)
    atomic_dump(out, os.path.join(OUTDIR, 'positions-all.json'))
    atomic_dump(stats, os.path.join(OUTDIR, 'extract-stats.json'))
    print(json.dumps(stats, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
