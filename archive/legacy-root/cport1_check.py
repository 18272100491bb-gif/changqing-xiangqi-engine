#!/usr/bin/env python3
"""第三十五轮 C 移植第一阶段等价门 + 测速（不过门不继续）：

门1 着法集合等价：7,272 校准局面，C bd_gen 合法着集合（双方各算）
    == Python engine_v516r.legal_moves 集合，逐局面比对。
门2 评估等价：同 7,272 局面，C 常驻棋盘 bd_eval == Python evaluate。
门3 perft 节点等价：普查 33 局面 depth=3，C bd_perft == Python
    perft（legal_moves 递归）；另记 C depth=4 计数与双方耗时。
门4 make/unmake 完整性：33 局面各做 80 步随机合法着（固定种子）
    后全数 unmake，常驻棋盘须与原局面逐格一致。
附带锚点：初始局面 perft(1..3) 与公认值 (44, 1920, 79666) 对照
    （Python 与 C 都须命中）。
测速：33 局面 perft(3) 节点/秒，C vs Python。
"""
import json, os, random, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('EVAL_NEW', '')
os.environ.setdefault('EVAL_ABLATE', '')
import engine_v516r as py
import cboard as cb
from census import suite

BASE = os.path.dirname(os.path.abspath(__file__))


def perft_py(board, color, depth):
    if depth == 0:
        return 1
    moves = py.legal_moves(board, color)
    if depth == 1:
        return len(moves)
    opp = 'b' if color == 'r' else 'r'
    total = 0
    for frm, to in moves:
        cap = board[to]
        board[to] = board[frm]
        board[frm] = None
        total += perft_py(board, opp, depth - 1)
        board[frm] = board[to]
        board[to] = cap
    return total


def main():
    out = {}
    # ---- 附带锚点：初始局面 perft ----
    b0, _ = py.parse_fen(py.START_FEN)
    anchor = {}
    for d, want in ((1, 44), (2, 1920), (3, 79666)):
        cb.set_board(b0)
        got_c = cb.perft(0, d)
        got_py = perft_py(b0[:], 'r', d)
        anchor[d] = {'c': got_c, 'py': got_py, 'known': want,
                     'ok': got_c == want == got_py}
    out['anchor_startpos'] = anchor
    print('anchor', json.dumps(anchor))

    # ---- 门1 + 门2：7,272 校准局面 ----
    pos = json.load(open(os.path.join(BASE, 'calib-positions.json')))
    mv_bad = ev_bad = 0
    mv_examples, ev_examples = [], []
    t0 = time.time()
    for i, p in enumerate(pos):
        board, turn = py.parse_fen(p['fen'])
        cb.set_board(board)
        for color in ('r', 'b'):
            want = set(py.legal_moves(board, color))
            got = set(cb.gen(0 if color == 'r' else 1))
            if want != got:
                mv_bad += 1
                if len(mv_examples) < 5:
                    mv_examples.append({'fen': p['fen'], 'color': color,
                                        'only_py': sorted(want - got)[:4],
                                        'only_c': sorted(got - want)[:4]})
        if cb.evaluate() != py.evaluate(board):
            ev_bad += 1
            if len(ev_examples) < 5:
                ev_examples.append({'fen': p['fen'],
                                    'py': py.evaluate(board),
                                    'c': cb.evaluate()})
    out['gate1_movegen'] = {'positions': len(pos), 'mismatch_sides': mv_bad,
                            'examples': mv_examples,
                            'pass': mv_bad == 0}
    out['gate2_eval'] = {'positions': len(pos), 'mismatches': ev_bad,
                         'examples': ev_examples, 'pass': ev_bad == 0}
    print('gate1', out['gate1_movegen']['mismatch_sides'], 'gate2',
          out['gate2_eval']['mismatches'], f'({time.time() - t0:.0f}s)')

    # ---- 门3 + 测速：普查 33 局面 perft(3) ----
    cases = suite()
    rows = []
    ok3 = True
    t_py = t_c = 0.0
    nodes3 = 0
    for c in cases:
        board, side = c['board'], c['side']
        ci = 0 if side == 'r' else 1
        t0 = time.time()
        np_ = perft_py(board[:], side, 3)
        t_py += time.time() - t0
        cb.set_board(board)
        t0 = time.time()
        nc = cb.perft(ci, 3)
        t_c += time.time() - t0
        nc4 = cb.perft(ci, 4)
        nodes3 += nc
        if np_ != nc:
            ok3 = False
        rows.append({'tag': c['tag'], 'perft3_py': np_, 'perft3_c': nc,
                     'perft4_c': nc4})
    out['gate3_perft'] = {'positions': len(cases), 'pass': ok3, 'rows': rows}
    out['speed'] = {'perft3_nodes': nodes3,
                    'py_seconds': round(t_py, 2), 'c_seconds': round(t_c, 3),
                    'py_nps': round(nodes3 / t_py) if t_py else None,
                    'c_nps': round(nodes3 / t_c) if t_c else None,
                    'speedup': round(t_py / t_c, 1) if t_c else None}
    print('gate3', ok3, 'speed', json.dumps(out['speed']))

    # ---- 门4：make/unmake 完整性 ----
    rng = random.Random(20261216)
    ok4 = True
    for c in cases:
        board, side = c['board'], c['side']
        cb.set_board(board)
        orig = cb.encode(board)
        color = 0 if side == 'r' else 1
        played = 0
        for _ in range(80):
            ms = cb.gen(color)
            if not ms:
                break
            cb.make(rng.choice(ms))
            played += 1
            color ^= 1
        for _ in range(played):
            cb.unmake()
        buf = cb.get_board()
        if cb.encode(buf) != orig:
            ok4 = False
    out['gate4_make_unmake'] = {'positions': len(cases), 'pass': ok4}
    print('gate4', ok4)

    out['all_pass'] = all([out['gate1_movegen']['pass'],
                           out['gate2_eval']['pass'],
                           out['gate3_perft']['pass'],
                           out['gate4_make_unmake']['pass'],
                           all(a['ok'] for a in anchor.values())])
    with open(os.path.join(BASE, 'cport1-result.json'), 'w') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print('ALL PASS' if out['all_pass'] else 'GATE FAILED')
    sys.exit(0 if out['all_pass'] else 1)


if __name__ == '__main__':
    main()
