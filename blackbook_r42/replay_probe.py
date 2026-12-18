#!/usr/bin/env python3
"""黑方库小探针：新鲜限强对手模拟 + 天梯败局字面回放。

模拟：红方官方皮卡鱼 UCI_Elo1800/1000ms（同天梯），黑方只查书，书外即停；
记出口 ply、出口 FEN。出口分另由满血皮卡鱼 d16 评（--eval-exits）。
字面回放：黑走书着，红照棋谱着法（合法才继续），量接管形状——黑着一改红着
意图就变了，这只是形状读数，不是反事实棋力。
"""
import argparse, json, glob, os, subprocess, sys
from multiprocessing import Pool

AP = argparse.ArgumentParser()
AP.add_argument('--book', required=True)
AP.add_argument('--repo', default='.')
AP.add_argument('--elo-bin', default='pika-elo/pikafish')
AP.add_argument('--pika', default=os.environ.get('PIKAFISH_BIN', 'Pikafish/src/pikafish'))
AP.add_argument('--sims-per-opening', type=int, default=100)
AP.add_argument('--workers', type=int, default=4)
AP.add_argument('--out', required=True)
AP.add_argument('--games-glob', default=None)
AP.add_argument('--openings', default=None)
A = AP.parse_args()
sys.path.insert(0, os.path.abspath(A.repo))
import engine_v516r as E  # noqa
BOOK = json.load(open(A.book))['moves']
OPENINGS = ['h2e2', 'b2e2', 'g3g4', 'c3c4']

def apply_board(b, u):
    f, t = E.uci_to_move(u); b[t] = b[f]; b[f] = None; return b

class UCI:
    def __init__(self, path, opts):
        self.p = subprocess.Popen([os.path.abspath(path)], stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, text=True, bufsize=1,
            cwd=os.path.dirname(os.path.abspath(path)))
        self.send('uci'); self.wait('uciok')
        for k, v in opts.items(): self.send(f'setoption name {k} value {v}')
        self.send('isready'); self.wait('readyok')
    def send(self, s): self.p.stdin.write(s + '\n'); self.p.stdin.flush()
    def wait(self, t):
        L = []
        while True:
            l = self.p.stdout.readline()
            if not l: raise RuntimeError('engine died')
            L.append(l.strip())
            if t in l: return L
    def bestmove_moves(self, moves, cmd):
        self.send('position startpos moves ' + ' '.join(moves)); self.send(cmd)
        return self.wait('bestmove')[-1].split()[1]
    def eval_fen(self, fen, depth=16):
        self.send('ucinewgame'); self.send('isready'); self.wait('readyok')
        self.send(f'position fen {fen} - - 0 1'); self.send(f'go depth {depth}')
        cp = None
        for l in self.wait('bestmove'):
            a = l.split()
            if len(a) > 8 and a[0] == 'info' and 'score' in a and 'pv' in a:
                j = a.index('score')
                if a[j+1] == 'cp': cp = int(a[j+2])
        return cp

_opp = None; _full = None
def init_worker():
    global _opp, _full
    _opp = UCI(A.elo_bin, {'Threads': 1, 'Hash': 128, 'UCI_LimitStrength': 'true', 'UCI_Elo': 1800})
    _full = UCI(A.pika, {'Threads': 1, 'Hash': 128})

def simulate(task):
    opening, idx = task
    _opp.send('ucinewgame'); _opp.send('isready'); _opp.wait('readyok')
    moves = [opening]; b, _ = E.parse_fen(E.START_FEN); apply_board(b, opening)
    book_moves = 0; exit_reason = None
    while True:
        fen = E.to_fen(b, 'b')
        u = BOOK.get(fen)
        if u is None:
            exit_reason = 'out_of_book'; break
        if E.uci_to_move(u) not in E.legal_moves(b, 'b'):
            exit_reason = 'illegal_book_move'; break
        moves.append(u); apply_board(b, u); book_moves += 1
        if not E.legal_moves(b, 'r'):
            exit_reason = 'red_no_moves'; break
        red = _opp.bestmove_moves(moves, 'go movetime 1000')
        moves.append(red); apply_board(b, red)
        if len(moves) > 40:
            exit_reason = 'too_long'; break
    exit_fen = E.to_fen(b, 'b') if exit_reason == 'out_of_book' else E.to_fen(b, 'r' if len(moves) % 2 == 0 else 'b')
    # 出口局面：黑行棋（out_of_book）时 d16 分即黑视角；其余情况记 None
    cp = _full.eval_fen(exit_fen) if exit_reason == 'out_of_book' else None
    return {'opening': opening, 'idx': idx, 'moves': moves, 'book_moves': book_moves,
            'exit_ply': len(moves) + 1, 'exit_reason': exit_reason,
            'exit_fen': exit_fen, 'exit_cp_black': cp}

def literal_replay(games):
    out = []
    for g in games:
        b, _ = E.parse_fen(E.START_FEN); moves = []
        book_moves = 0; reason = None; diverged = 0
        mv = g['moves']
        apply_board(b, mv[0]); moves.append(mv[0])
        i = 1
        while i < len(mv):
            fen = E.to_fen(b, 'b'); u = BOOK.get(fen)
            if u is None: reason = 'out_of_book'; break
            if E.uci_to_move(u) not in E.legal_moves(b, 'b'): reason = 'illegal'; break
            if u != mv[i]: diverged += 1
            moves.append(u); apply_board(b, u); book_moves += 1; i += 1
            if i >= len(mv): reason = 'game_end'; break
            if E.uci_to_move(mv[i]) not in E.legal_moves(b, 'r'):
                reason = 'recorded_red_illegal'; break
            moves.append(mv[i]); apply_board(b, mv[i]); i += 1
        out.append({'opening': g['opening'], 'result': g['result'], 'book_moves': book_moves,
                    'exit_ply': len(moves) + 1, 'reason': reason, 'diverged_black': diverged,
                    'moves': moves, 'exit_fen_black': E.to_fen(b, 'b') if reason == 'out_of_book' else None})
    return out

def main():
    tasks = [(op, i) for op in (A.openings.split(',') if A.openings else OPENINGS) for i in range(A.sims_per_opening)]
    with Pool(A.workers, initializer=init_worker) as pool:
        sims = pool.map(simulate, tasks)
    result = {'sims': sims}
    if A.games_glob:
        games = [json.load(open(f)) for f in glob.glob(A.games_glob)]
        games = [g for g in games if g['opponent']['options']['UCI_Elo'] == 1800]
        result['literal'] = literal_replay(games)
        result['literal_losses'] = literal_replay([g for g in games if g['result'] == 'red_win'])
    json.dump(result, open(A.out, 'w'), ensure_ascii=False)
    print('sims', len(sims), 'literal', len(result.get('literal', [])))

if __name__ == '__main__':
    main()
