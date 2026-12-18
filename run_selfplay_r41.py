#!/usr/bin/env python3
"""第41轮红黑差对照组：皮卡鱼 UCI_Elo 1800 自打自，量先手优势本身。

咱组合版天梯执红 1889、执黑 1729，红黑差 160 分（final-1100-r41.md）。
象棋先手本来就有优势，这一场把对手自己放两边，同口径量出"先手值
多少"，剩下的超额才是咱该追的短板。

口径逐项照抄天梯运行器 run_ladder_r41.py：
- 开局 match_runner.OPENINGS 四首着 ['h2e2','b2e2','g3g4','c3c4']，
  idx%4 轮换、首着强制（天梯里红方不管是咱还是皮卡鱼，首着都强制）。
- 裁决一字未动：240 半步上限、三次重复和、60 步无吃子和、非法着判负、
  无合法着按绝杀/困毙判负；重复判定用 FEN 计数，时机同天梯（走子前查）。
- 皮卡鱼 Pikafish-2023-03-05 官方发布版，验二进制/NNUE 哈希，
  Threads1/Hash128/UCI_LimitStrength=true/UCI_Elo=1800，movetime 1000ms/步。
- 棋盘/合法着/将军判定走 engine_v516r（cengine 转引的同一套函数，
  天梯用的就是它们），本场不搜我方引擎，不用编 C 库。

跟天梯唯一的结构差异（故意的）：红黑各一个独立皮卡鱼进程。天梯里
皮卡鱼只下一边、置换表里只有自己的搜索；要是自打自共用一个进程，
两边共享置换表就不是两个独立对手了。每局两个进程都新起、ucinewgame。

随机性：seed 只落盘不被消费（同天梯）。限强皮卡鱼内部带随机——天梯
棋谱实测，它执黑对同一首着的应着散在 4 种着法上（每种 16-51 局），
1400 局天梯只有 1 对着法序列完全重复。聚合时会再查本场重复局并
说明去重口径，不靠假设。

分片按局号连续切块，不用 idx%片数：20 片时 idx%20 会让每片只拿到
一种开局（20 是 4 的倍数），主机快慢就和开局混在一起了。连续切
60 局/片，每片四种开局各 15 局，天然平衡。

用法：MODE=attest|play MANIFEST GAMES SHARD_INDEX/SHARD_TOTAL POOL_SIZE
OUT_DIR。IDXS 可选（冒烟用，逗号分隔，绕开分片切块）。
"""
import hashlib, json, os, subprocess, sys, time
from multiprocessing import Pool

BASE = os.path.dirname(os.path.abspath(__file__))
MANIFEST_PATH = os.environ.get('MANIFEST', 'match_manifest_selfplay_r41.json')
MODE = os.environ.get('MODE', 'attest')

with open(os.path.join(BASE, MANIFEST_PATH)) as f:
    MANIFEST = json.load(f)

PREFIX = MANIFEST.get('file_prefix', 'gsp18')
OUT_DIR = os.path.join(BASE, os.environ.get('OUT_DIR', '.'))
os.makedirs(OUT_DIR, exist_ok=True)
OPP = MANIFEST['opponent']
assert OPP['type'] == 'pikafish_uci_elo'
assert OPP['options']['UCI_Elo'] == 1800 and OPP['movetime_ms'] == 1000


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def attest_opponent():
    """同 run_ladder_r41.py：二进制/NNUE 哈希 + uci 选项回显含限强两项。"""
    bin_path = os.path.join(BASE, OPP['binary'])
    nnue_path = os.path.join(BASE, OPP['nnue'])
    got_bin = sha256_of(bin_path)
    if got_bin != OPP['binary_sha256']:
        print(f'OPP ATTEST FAIL: binary sha256 {got_bin} != manifest '
              f'{OPP["binary_sha256"]}. Refusing.', flush=True)
        sys.exit(6)
    got_nnue = sha256_of(nnue_path)
    if got_nnue != OPP['nnue_sha256']:
        print(f'OPP ATTEST FAIL: nnue sha256 {got_nnue} != manifest '
              f'{OPP["nnue_sha256"]}. Refusing.', flush=True)
        sys.exit(6)
    p = subprocess.Popen([bin_path], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, text=True,
                         cwd=os.path.dirname(bin_path))
    p.stdin.write('uci\n')
    p.stdin.flush()
    names = []
    while True:
        line = p.stdout.readline()
        if not line:
            print('OPP ATTEST FAIL: engine died during uci.', flush=True)
            sys.exit(6)
        if line.startswith('option name '):
            names.append(line.split(' type ')[0][len('option name '):])
        if 'uciok' in line:
            break
    p.stdin.write('quit\n')
    p.stdin.flush()
    p.wait(timeout=5)
    for need in ('UCI_LimitStrength', 'UCI_Elo'):
        if need not in names:
            print(f'OPP ATTEST FAIL: option {need} missing from uci echo '
                  f'({names}). Refusing.', flush=True)
            sys.exit(6)
    report = {'release': OPP['release'], 'binary_sha256': got_bin,
              'nnue_sha256': got_nnue, 'options': OPP['options'],
              'movetime_ms': OPP['movetime_ms'],
              'uci_options_seen': names}
    print(f'OPP ATTESTED {json.dumps(report, ensure_ascii=False)}',
          flush=True)
    return report


OPP_REPORT = attest_opponent()

if MODE == 'attest':
    print('ATTEST-ONLY OK [selfplay]')
    sys.exit(0)

import engine_v516r as ev  # noqa: E402  天梯 cengine 转引的同一套棋盘函数
from match_runner import OPENINGS  # noqa: E402
assert OPENINGS == ['h2e2', 'b2e2', 'g3g4', 'c3c4'], OPENINGS


def board_after(moves):
    # 同 run_stage3_v514.board_after（那边 import 会拖进 engine_v514，抄三行省事）
    board, _ = ev.parse_fen(ev.START_FEN)
    for u in moves:
        f, t = ev.uci_to_move(u); board[t] = board[f]; board[f] = None
    return board


def material(board):
    vals = {'R': 900, 'N': 450, 'C': 450, 'P': 100, 'A': 200, 'B': 200, 'K': 0}
    return sum(vals[p.upper()] * (1 if p.isupper() else -1) for p in board if p)


def atomic_dump(obj, fn):
    tmp = fn + f'.tmp{os.getpid()}'
    with open(tmp, 'w') as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, fn)


class OppElo:
    """同 run_ladder_r41.py 的对手类：常驻进程，限强选着全由内部机制。"""

    def __init__(self):
        bin_path = os.path.join(BASE, OPP['binary'])
        self.p = subprocess.Popen([bin_path], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True,
                                  bufsize=1,
                                  cwd=os.path.dirname(bin_path))
        self.send('uci')
        self.wait('uciok')
        for k, v in OPP['options'].items():
            vv = ('true' if v is True else 'false' if v is False else v)
            self.send(f'setoption name {k} value {vv}')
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
                return line

    def new_game(self):
        self.send('ucinewgame')
        self.send('isready')
        self.wait('readyok')

    def bestmove(self, moves):
        pos = 'position startpos'
        if moves:
            pos += ' moves ' + ' '.join(moves)
        self.send(pos)
        self.send(f"go movetime {int(OPP['movetime_ms'])}")
        line = self.wait('bestmove')
        return line.split()[1]

    def close(self):
        try:
            self.send('quit')
            self.p.wait(timeout=5)
        except Exception:
            self.p.kill()


def play_one(idx):
    fn = os.path.join(OUT_DIR, f'{PREFIX}-game-{idx}.json')
    if os.path.exists(fn):
        return json.load(open(fn))
    opening = OPENINGS[idx % len(OPENINGS)]
    seed = int(MANIFEST['seed_base']) + idx
    red, black = OppElo(), OppElo()
    red.new_game(); black.new_game()
    moves, log, seen, no_cap = [], [], {}, 0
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
                uci = (red if turn == 'r' else black).bestmove(moves)
            move = ev.uci_to_move(uci)
            if move not in legal:
                result = 'black_win' if turn == 'r' else 'red_win'
                reason = f'非法着 {uci}'
                break
            piece, cap = board[move[0]], board[move[1]]
            log.append({'ply': len(moves) + 1, 'side': turn, 'move': uci,
                        'piece': piece, 'capture': cap,
                        'material_red_before': material(board),
                        'in_check_before': ev.in_check(board, turn)})
            no_cap = 0 if cap else no_cap + 1
            moves.append(uci)
    finally:
        red.close(); black.close()
    g = {'game_index': idx, 'opening': opening,
         'red': OPP_REPORT, 'black': OPP_REPORT,
         'manifest_id': MANIFEST['match_id'], 'seed': seed,
         'result': result, 'reason': reason, 'plies': len(moves),
         'moves': moves, 'log': log, 'seconds': round(time.time() - t0, 1)}
    atomic_dump(g, fn)
    print(f"{PREFIX} #{idx} {opening}: {result} {reason} "
          f"{g['plies']}plies {g['seconds']}s", flush=True)
    return g


if __name__ == '__main__':
    n = int(os.environ.get('GAMES', '1200'))
    si = int(os.environ.get('SHARD_INDEX', '0'))
    st = int(os.environ.get('SHARD_TOTAL', '1'))
    if os.environ.get('IDXS'):
        idxs = [int(x) for x in os.environ['IDXS'].split(',') if x != '']
    else:
        assert n % st == 0 and (n // st) % 4 == 0, (n, st)  # 每片四开局等量
        per = n // st
        idxs = list(range(si * per, (si + 1) * per))
    with Pool(int(os.environ.get('POOL_SIZE', '4'))) as pool:
        games = pool.map(play_one, idxs)
    games.sort(key=lambda g: g['game_index'])
    atomic_dump(games, os.path.join(
        OUT_DIR, f'results-{PREFIX}-shard{si}of{st}.json'))
    w = sum(g['result'] == 'red_win' for g in games)
    d = sum(g['result'] == 'draw' for g in games)
    l = len(games) - w - d
    print(f'SELFPLAY shard{si}/{st} {len(games)}局 红{w}W {d}D 黑{l}W '
          f'red_score={(w + d / 2) / max(1, len(games)):.1%}', flush=True)
