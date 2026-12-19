#!/usr/bin/env python3
"""裁定单元测试。循环局面取自 r44 天梯真局（局号标在用例里），
把循环走两遍让局面第三次出现，验判法和引擎禁着。"""
import sys
sys.path.insert(0, '.')
import adjudication as A
import engine_v516r as py

CASES = [
    # (名, 循环起点FEN, 循环着法, 期望verdict, 期望reason)
    ('长将 red-318', '3k5/1R2a4/c3b2c1/p5r1p/4n4/4p4/P7P/3C5/5N3/2BAKAB2 w',
     ['b8b9', 'd9d8', 'b9b8', 'd8d9'], 'red_loss', '长将判负'),
    ('闲着重复 black-183', '4kab2/4a4/3cb1R2/p1p1p3p/1r2r4/4N1R2/P3P3P/4B2C1/9/2BAKA3 w',
     ['g7g8', 'd7d8', 'g8g7', 'd8d7'], 'draw', '三次重复'),
    ('长捉 black-50', '4kab2/2R1a4/4b4/C1p6/P3P4/2P5P/4r4/4B4/9/2BAKA3 w',
     ['e5d5', 'e3d3', 'd5e5', 'd3e3'], 'black_loss', '长捉判负'),
]

def play(fen, moves):
    board, turn = py.parse_fen(fen)
    pos = [py.to_fen(board, turn)]
    for u in moves:
        mv = py.uci_to_move(u)
        assert mv in py.legal_moves(list(board), turn), (u, pos[-1])
        board[mv[1]] = board[mv[0]]; board[mv[0]] = None
        turn = 'b' if turn == 'r' else 'r'
        pos.append(py.to_fen(board, turn))
    return pos, board, turn

def main():
    for name, fen, cyc, want_v, want_r in CASES:
        pos, _, _ = play(fen, cyc * 2)
        v = A.repetition_verdict(pos, cyc * 2)
        assert v and v['verdict'] == want_v and v['reason'] == want_r, (name, v)
        # 只走一遍循环（局面第二次）不该裁
        pos1, _, _ = play(fen, cyc)
        assert A.repetition_verdict(pos1, cyc) is None, name
        print('ok', name, v['per_side'])
    # 禁着：长将局走完一遍半循环、轮到红方再将军时，那手必须被禁
    name, fen, cyc, _, _ = CASES[0]
    hist = cyc + cyc[:2]          # 红将、黑应、红将、黑应、红将、黑应
    pos, board, turn = play(fen, hist)
    assert turn == 'r'
    banned = A.losing_moves(board, 'r', pos, hist)
    assert py.uci_to_move(cyc[2]) in banned, banned
    print('ok 禁着直接补全', {py.move_to_uci(k): v for k, v in banned.items()})
    # 禁着：对方应着补全那层。走一遍循环+红第一将之前，
    # 红再走 cyc[0] 将军，黑应将 cyc[1] 就把局面送回第三次？数清：
    # 起点出现于0,4；cyc0后局面出现于1,5 —— 还差一圈，这手不该禁。
    pos, board, turn = play(fen, cyc)
    banned = A.losing_moves(board, 'r', pos, cyc)
    assert py.uci_to_move(cyc[0]) not in banned, banned
    print('ok 还差一圈不误禁正常将军')
    # 自然限着：120 半步、将军封顶10、吃子清零
    c, cc = 0, {'r': 0, 'b': 0}
    for i in range(30):
        c, cc = A.natural_limit_step(c, cc, 'r', False, True)
    assert c == 10, (c, cc)
    c, cc = A.natural_limit_step(c, cc, 'b', True, False)
    assert c == 0 and cc == {'r': 0, 'b': 0}
    print('ok 自然限着 check10')
    # 子力不足
    b, _ = py.parse_fen('4k4/4a4/9/9/9/9/9/9/4A4/4K4 w')
    assert A.insufficient_material(b)
    b, _ = py.parse_fen('4k4/9/9/9/4P4/9/9/9/9/4K4 w')
    assert not A.insufficient_material(b)
    print('ok 子力不足')
    print('ALL PASS')

if __name__ == '__main__':
    main()
