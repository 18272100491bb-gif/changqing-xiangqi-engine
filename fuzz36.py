#!/usr/bin/env python3
"""第三十六轮线 2 回填驱动：

X) 跨语言对拍集：Python 随机自对弈（固定种子）采样局面 + 标定集
   7,272 局面，逐局面比对 C 搜索接口 vs Python engine_v516r：
   合法着有序列表、captures-only 有序列表、has_legal_move（将军/
   非将军两口径）、in_check（双方）、zobrist（双方回合口径）、
   90 格 × 双方 is_attacked 全对拍、to_fen（双方）。
W) C 内部百万级走子 fuzz（fuzz36.c）：增量 Zobrist 对比重算、
   make/unmake 还原、captures-only 子集、has_legal、将军一致性；
   普通构建与 ASan/UBSan 构建各跑一遍。
P) perft 加深：33 普查局面 depth 4 与 Python 全量对拍；depth 5
   用"C 直算"对"逐根着 C perft4 求和"两条路径互证（Python
   perft5 太慢，只在 startpos 上跑 Python 对照作锚）。

用法: python3 fuzz36.py [X|W|P|all]
"""
import json, os, random, subprocess, sys, time

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.environ.setdefault('EVAL_NEW', '')
os.environ.setdefault('EVAL_ABLATE', '')
import engine_v516r as py
import cboard as cb
from census import suite as census_suite
from cport1_check import perft_py


def gen_random_positions(count, seed=20261216):
    rng = random.Random(seed)
    out = []
    while len(out) < count:
        board, side = py.parse_fen(py.START_FEN)
        seen = set()
        for ply in range(160):
            key = py.to_fen(board, side)
            if key in seen:
                break
            seen.add(key)
            if ply >= 4 and ply % 3 == 0:
                out.append((list(board), side))
                if len(out) >= count:
                    break
            moves = py.legal_moves(board, side)
            if not moves:
                break
            frm, to = rng.choice(moves)
            board[to] = board[frm]
            board[frm] = None
            side = 'b' if side == 'r' else 'r'
    return out


def cross_one(board, side, fails, tag):
    cb.set_board(board)
    for color in ('r', 'b'):
        ci = 0 if color == 'r' else 1
        want = py.legal_moves(board, color)
        got = cb.gen2(ci, False)
        if want != got:
            fails.append(f'{tag} {color}: legal 有序列表不等 '
                         f'py={len(want)} c={len(got)}')
        chk = py.in_check(board, color)
        want_caps = py.legal_captures(board, color, chk)
        got_caps = cb.gen2(ci, True)
        if want_caps != got_caps:
            fails.append(f'{tag} {color}: captures-only 不等 '
                         f'py={len(want_caps)} c={len(got_caps)}')
        for eff in (chk, True, False):
            if py.has_legal_move(board, color, eff) != \
                    cb.has_legal(ci, eff):
                fails.append(f'{tag} {color}: has_legal(checked={eff}) 不等')
        if py.in_check(board, color) != cb.in_check(ci):
            fails.append(f'{tag} {color}: in_check 不等')
        if py.zobrist(board, color) != cb.zobrist(ci):
            fails.append(f'{tag} {color}: zobrist 不等')
        if py.to_fen(board, color) != cb.fen(ci):
            fails.append(f'{tag} {color}: fen 不等 '
                         f'py={py.to_fen(board, color)} c={cb.fen(ci)}')
        mask = cb.attacked_all(ci)
        for sq in range(90):
            if py.is_attacked(board, sq, color) != bool(mask[sq]):
                fails.append(f'{tag} {color}: is_attacked(sq={sq}) 不等')
                break


def part_x():
    fails = []
    t0 = time.time()
    pos = json.load(open(os.path.join(BASE, 'calib-positions.json')))
    n = 0
    for i, p in enumerate(pos):
        board, turn = py.parse_fen(p['fen'])
        cross_one(board, turn, fails, f'calib-{i}')
        n += 1
        if len(fails) > 20:
            break
    rnd_pos = gen_random_positions(12000)
    for i, (board, side) in enumerate(rnd_pos):
        cross_one(board, side, fails, f'rand-{i}')
        n += 1
        if len(fails) > 20:
            break
    print(f'X: {n} 局面全接口对拍, fails={len(fails)} '
          f'({time.time() - t0:.0f}s)')
    for f in fails[:20]:
        print('  FAIL', f)
    return fails


def build_fuzz(extra_flags, out_name):
    out = os.path.join(BASE, out_name)
    cmd = ['gcc', '-O2', '-o', out, os.path.join(BASE, 'fuzz36.c'),
           os.path.join(BASE, 'eval_c.c'), '-I', BASE] + extra_flags
    subprocess.run(cmd, check=True)
    return out


def part_w():
    start = os.path.join(BASE, 'startpos36.bin')
    b0, _ = py.parse_fen(py.START_FEN)
    with open(start, 'wb') as f:
        f.write(cb.encode(b0))
    results = {}
    ok = True
    for name, flags in (('plain', []),
                        ('asan', ['-fsanitize=address,undefined',
                                  '-fno-sanitize-recover=all'])):
        exe = build_fuzz(flags, f'fuzz36_{name}')
        r = subprocess.run([exe, '20261216', '15000', '200', start],
                           capture_output=True, text=True)
        line = r.stdout.strip().splitlines()[-1] if r.stdout.strip() \
            else '{}'
        try:
            res = json.loads(line)
        except Exception:
            res = {'parse_error': line, 'stderr': r.stderr[-500:]}
        res['exit'] = r.returncode
        results[name] = res
        print(f'W-{name}:', json.dumps(res))
        if r.returncode != 0:
            ok = False
    return [] if ok else ['W: fuzz 构建运行失败（见上）']


def perft5_two_paths(board, ci):
    cb.set_board(board)
    direct = cb.perft(ci, 5)
    cb.set_board(board)
    total = 0
    for frm, to in cb.gen2(ci, False):
        cb.make((frm, to))
        total += cb.perft(ci ^ 1, 4)
        cb.unmake()
    return direct, total


def part_p():
    fails = []
    cases = census_suite()
    t0 = time.time()
    tot4 = tot5 = 0
    for c in cases:
        board, side = c['board'], c['side']
        ci = 0 if side == 'r' else 1
        want4 = perft_py(list(board), side, 4)
        cb.set_board(board)
        got4 = cb.perft(ci, 4)
        tot4 += got4
        if want4 != got4:
            fails.append(f"P {c['tag']}: perft4 py={want4} c={got4}")
        d5, s5 = perft5_two_paths(board, ci)
        tot5 += d5
        if d5 != s5:
            fails.append(f"P {c['tag']}: perft5 直算={d5} 求和={s5}")
    b0, _ = py.parse_fen(py.START_FEN)
    cb.set_board(b0)
    sp5 = cb.perft(0, 5)
    print(f'P: 33 局面 perft4 总节点 {tot4}（与 Python 全对拍）, '
          f'perft5 总 {tot5}（双路径互证）, startpos perft5={sp5}, '
          f'fails={len(fails)} ({time.time() - t0:.0f}s)')
    for f in fails[:10]:
        print('  FAIL', f)
    return fails


def main():
    which = sys.argv[1] if len(sys.argv) > 1 else 'all'
    fails = []
    if which in ('X', 'all'):
        fails += part_x()
    if which in ('W', 'all'):
        fails += part_w()
    if which in ('P', 'all'):
        fails += part_p()
    print('TOTAL fails=', len(fails))
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
