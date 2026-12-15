#!/usr/bin/env python3
"""咱引擎执黑 vs Pikafish（UCI，限深）对打脚本。
用法：python3 match_runner.py <pikafish_binary> [depths=4,6,8,10] [games_per=4]
无二进制时 --selftest：咱引擎 depth2 执红 vs depth3 执黑打一盘验证流程。
结果写 results.json。
"""
import json, subprocess, sys, time
from our_engine import (Engine, START_FEN, parse_fen, to_fen, legal_moves,
                        evaluate, move_to_uci, uci_to_move, in_check)

OPENINGS = ['h2e2', 'b2e2', 'g3g4', 'c3c4']  # 炮二平五/炮八平五/兵三进一/兵七进一

class Pikafish:
    def __init__(self, path):
        self.p = subprocess.Popen([path], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True, bufsize=1)
        self.send('uci'); self.wait('uciok')
        self.send('setoption name Threads value 1')
        self.send('setoption name Hash value 16')
        self.send('isready'); self.wait('readyok')

    def send(self, s):
        self.p.stdin.write(s + '\n'); self.p.stdin.flush()

    def wait(self, token):
        while True:
            line = self.p.stdout.readline()
            if not line:
                raise RuntimeError('pikafish exited')
            if token in line:
                return line

    def bestmove(self, moves_uci, depth):
        pos = 'position startpos'
        if moves_uci:
            pos += ' moves ' + ' '.join(moves_uci)
        self.send(pos)
        self.send(f'go depth {depth}')
        line = self.wait('bestmove')
        return line.split()[1]

    def close(self):
        try:
            self.send('quit'); self.p.wait(timeout=5)
        except Exception:
            self.p.kill()

def classify(board_before, move, color, ply):
    """粗分类咱引擎这手可能犯的错（启发式，报告里人工复核）。"""
    tags = []
    frm, to = move
    p, cap = board_before[frm], board_before[to]
    tx, ty = to % 9, to // 9
    if cap is not None and cap.upper() == 'P' and p.upper() in ('R', 'C'):
        if (color == 'b' and ty >= 7) or (color == 'r' and ty <= 2):
            tags.append('贪吃深入')
    if p.upper() == 'K' and tx == 4:
        tags.append('帅进中宫')
    if p.upper() == 'B' and tx in (0, 8):
        tags.append('象堵车路嫌疑')
    return tags

def play_game(red_fn, black_engine, opening, max_ply=160):
    board, _ = parse_fen(START_FEN)
    moves, log = [], []
    seen = {}
    no_capture = 0
    # 红方开局首着强制
    frm, to = uci_to_move(opening)
    board[to] = board[frm]; board[frm] = None
    moves.append(opening)
    turn = 'b'
    result, reason = 'draw', '步数上限'
    while len(moves) < max_ply:
        legal = legal_moves(board, turn)
        if not legal:
            result = 'black_win' if turn == 'r' else 'red_win'
            reason = '绝杀' if in_check(board, turn) else '困毙'
            break
        key = to_fen(board, turn)
        seen[key] = seen.get(key, 0) + 1
        if seen[key] >= 3:
            result, reason = 'draw', '三次重复'
            break
        if no_capture >= 60:
            result, reason = 'draw', '60步无吃子'
            break
        eval_before = evaluate(board)
        if turn == 'r':
            uci = red_fn(moves)
            move = uci_to_move(uci)
            if move not in legal:
                result, reason = 'black_win', f'红方非法着 {uci}'
                break
        else:
            move, _ = black_engine.best_move(board, 'b')
            uci = move_to_uci(move)
        tags = classify(board, move, turn, len(moves)) if turn == 'b' else []
        cap = board[move[1]]
        no_capture = 0 if cap else no_capture + 1
        board[move[1]] = board[move[0]]; board[move[0]] = None
        moves.append(uci)
        log.append({'ply': len(moves), 'side': turn, 'move': uci,
                    'capture': cap, 'eval_red': eval_before, 'tags': tags})
        turn = 'r' if turn == 'b' else 'b'
    return {'opening': opening, 'result': result, 'reason': reason,
            'plies': len(moves), 'moves': moves, 'log': log}

def main():
    if len(sys.argv) > 1 and sys.argv[1] == '--selftest':
        red = Engine(depth=2); black = Engine(depth=3)
        def red_fn(moves):
            b, _ = parse_fen(START_FEN)
            for u in moves:
                f, t = uci_to_move(u); b[t] = b[f]; b[f] = None
            m, _ = red.best_move(b, 'r')
            return move_to_uci(m)
        t0 = time.time()
        g = play_game(red_fn, black, OPENINGS[0], max_ply=120)
        print(g['result'], g['reason'], g['plies'], 'plies,',
              round(time.time()-t0, 1), 's')
        print(' '.join(g['moves'][:20]), '...')
        return
    binary = sys.argv[1]
    depths = [int(x) for x in (sys.argv[2].split(',') if len(sys.argv) > 2 else [4, 6, 8, 10])]
    games_per = int(sys.argv[3]) if len(sys.argv) > 3 else 4
    pika = Pikafish(binary)
    results = []
    try:
        for d in depths:
            for gi in range(games_per):
                black = Engine(depth=3)
                opening = OPENINGS[gi % len(OPENINGS)]
                t0 = time.time()
                g = play_game(lambda mv, d=d: pika.bestmove(mv, d), black, opening)
                g['pikafish_depth'] = d
                results.append(g)
                print(f"depth{d} game{gi+1} {opening}: {g['result']} "
                      f"{g['reason']} {g['plies']}plies {round(time.time()-t0)}s", flush=True)
                with open('results.json', 'w') as f:
                    json.dump(results, f, ensure_ascii=False, indent=1)
    finally:
        pika.close()
    print('done, results.json written')

if __name__ == '__main__':
    main()
