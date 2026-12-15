#!/usr/bin/env python3
"""第七轮：v5.8（v5.4基线+帅步/简化/SEE/马优先）执红 vs 阶段2模拟 50局；
depth16 复盘预定抽样12局（下标预先固定，避免挑样本）。
阶段2参数同第五/六轮：MultiPV8 depth10 softmax T=220。咱 depth4/4s 同 v5.4。
用法: python3 run_round7.py play|review
"""
import json, math, os, random, subprocess, sys, time
from multiprocessing import Pool
import engine_v514 as ev
from engine_v514 import START_FEN, parse_fen, to_fen, legal_moves, evaluate, move_to_uci, uci_to_move, in_check
from match_runner import OPENINGS, classify

BASE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(BASE, 'Pikafish/src/pikafish')
SAMPLE = [0,5,9,13,17,21,25,29,33,37,41,45]

class Pika:
    def __init__(self, multipv=1):
        self.p = subprocess.Popen([BIN], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  text=True, bufsize=1, cwd=os.path.join(BASE, 'Pikafish/src'))
        self.send('uci'); self.wait('uciok')
        self.send('setoption name Threads value 1')
        self.send('setoption name Hash value 128')
        self.send(f'setoption name MultiPV value {multipv}')
        self.send('isready'); self.wait('readyok')
    def send(self, s):
        self.p.stdin.write(s + '\n'); self.p.stdin.flush()
    def wait(self, token):
        lines = []
        while True:
            line = self.p.stdout.readline()
            if not line: raise RuntimeError('pikafish exited')
            lines.append(line.strip())
            if token in line: return lines
    def search(self, moves, depth, searchmove=None):
        pos = 'position startpos' + (' moves ' + ' '.join(moves) if moves else '')
        self.send(pos)
        self.send(f'go depth {depth}' + (f' searchmoves {searchmove}' if searchmove else ''))
        lines = self.wait('bestmove')
        best = lines[-1].split()[1]
        score, pv, cand, maxd = None, [], {}, -1
        for l in lines:
            if l.startswith('info depth') and ' score ' in l and ' pv ' in l:
                toks = l.split(); d = int(toks[2])
                mpv = int(toks[toks.index('multipv') + 1]) if 'multipv' in toks else 1
                si = toks.index('score'); stype, sval = toks[si+1], int(toks[si+2])
                cp = sval if stype == 'cp' else (10000 - abs(sval)*10) * (1 if sval > 0 else -1)
                mv = l.split(' pv ', 1)[1].split()[0]
                if d > maxd: maxd, cand = d, {}
                if d == maxd:
                    cand[mpv] = (cp, mv)
                    if mpv == 1:
                        score = {'type': stype, 'value': sval}
                        pv = l.split(' pv ', 1)[1].split()
        return best, score, pv, [cand[k] for k in sorted(cand)]
    def close(self):
        try:
            self.send('quit'); self.p.wait(timeout=5)
        except Exception:
            self.p.kill()

def board_after(moves):
    board, _ = parse_fen(START_FEN)
    for u in moves:
        f, t = uci_to_move(u); board[t] = board[f]; board[f] = None
    return board

def material(board):
    vals = {'R':900,'N':450,'C':450,'P':100,'A':200,'B':200,'K':0}
    return sum(vals[p.upper()] * (1 if p.isupper() else -1) for p in board if p)

class Skill2:
    def __init__(self, seed):
        self.rng = random.Random(seed); self.pika = Pika(multipv=8)
    def bestmove(self, moves):
        best, score, pv, cand = self.pika.search(moves, 10)
        if len(cand) <= 1: return best
        w = [math.exp(-max(0, cand[0][0]-cp)/170.0) for cp, _ in cand]
        return self.rng.choices([m for _, m in cand], weights=w)[0]
    def close(self): self.pika.close()

def play_one(idx):
    opening = OPENINGS[idx % len(OPENINGS)]
    seed = 20261215 + 2*100000 + 9000 + idx
    pika = Skill2(seed)
    moves, log, seen, no_cap = [], [], {}, 0
    result, reason = 'draw', '步数上限'
    red = ev.Engine(depth=5, time_limit=4.0)
    t0 = time.time()
    try:
        while len(moves) < 240:
            turn = 'r' if len(moves) % 2 == 0 else 'b'
            board = board_after(moves)
            legal = legal_moves(board, turn)
            if not legal:
                result = 'black_win' if turn == 'r' else 'red_win'
                reason = '绝杀' if in_check(board, turn) else '困毙'; break
            key = to_fen(board, turn); seen[key] = seen.get(key, 0) + 1
            if seen[key] >= 3: result, reason = 'draw', '三次重复'; break
            if no_cap >= 60: result, reason = 'draw', '60步无吃子'; break
            if len(moves) == 0:
                uci = opening
            elif turn == 'b':
                uci = pika.bestmove(moves)
            else:
                move, _ = red.best_move(board, 'r', seen=set(seen))
                uci = move_to_uci(move)
            move = uci_to_move(uci)
            if move not in legal:
                result = 'black_win' if turn == 'r' else 'red_win'
                reason = f'非法着 {uci}'; break
            piece, cap = board[move[0]], board[move[1]]
            log.append({'ply': len(moves)+1, 'side': turn, 'move': uci, 'piece': piece,
                        'capture': cap, 'our_eval_red_before': evaluate(board),
                        'material_red_before': material(board),
                        'in_check_before': in_check(board, turn),
                        'tags': classify(board, move, turn, len(moves)) if turn == 'r' else []})
            no_cap = 0 if cap else no_cap + 1
            moves.append(uci)
    finally:
        pika.close()
    g = {'game_index': idx, 'opening': opening, 'our_color': 'red', 'skill_level': 3,
         'engine_version': 'v5.14', 'seed': seed, 'result': result, 'reason': reason,
         'plies': len(moves), 'moves': moves, 'log': log,
         'seconds': round(time.time()-t0, 1)}
    json.dump(g, open(os.path.join(BASE, f's3v514-game-{idx}.json'), 'w'), ensure_ascii=False)
    print(f"v58 #{idx} {opening}: {result} {reason} {g['plies']}plies {g['seconds']}s", flush=True)
    return g

def review_game(game):
    pika = Pika(multipv=1)
    out = []
    try:
        for i, actual in enumerate(game['moves']):
            ply = i + 1
            side = 'r' if i % 2 == 0 else 'b'
            prefix = game['moves'][:i]
            best, sb, pvb, _ = pika.search(prefix, 16)
            if actual == best:
                sa, pva = sb, pvb
            else:
                _, sa, pva, _ = pika.search(prefix, 16, actual)
            both_cp = sb['type'] == 'cp' and sa['type'] == 'cp'
            loss = (sb['value'] - sa['value']) if both_cp else None
            board = board_after(prefix)
            f, t = uci_to_move(actual); bf, bt = uci_to_move(best)
            out.append({'ply': ply, 'side': side, 'actual': actual, 'best': best,
                        'is_best': actual == best, 'forced_opening': ply == 1,
                        'eval_before_side': sb, 'eval_after_side': sa,
                        'cp_loss': loss, 'cp_loss_clipped': max(0, loss) if loss is not None else None,
                        'mate_related': not both_cp,
                        'piece': board[f], 'capture': board[t],
                        'best_piece': board[bf], 'best_capture': board[bt],
                        'material_red_before': material(board),
                        'in_check_before': in_check(board, side),
                        'pv_best': pvb[:10], 'pv_actual': pva[:10]})
    finally:
        pika.close()
    rec = {**{k: game[k] for k in ('game_index','opening','result','reason','plies','moves')},
           'reviewed_moves': out}
    json.dump(rec, open(os.path.join(BASE, f"review-s3v514-game-{game['game_index']}.json"), 'w'),
              ensure_ascii=False)
    print(f"review v58 #{game['game_index']} done {len(out)} plies", flush=True)
    return rec

if __name__ == '__main__':
    mode = sys.argv[1]
    t0 = time.time()
    if mode == 'play':
        with Pool(2) as pool: games = pool.map(play_one, range(50))
        games.sort(key=lambda g: g['game_index'])
        json.dump(games, open(os.path.join(BASE, 'results-skill3-v514.json'), 'w'),
                  ensure_ascii=False, indent=1)
        from collections import Counter
        w = sum(g['result']=='red_win' for g in games)
        d = sum(g['result']=='draw' for g in games)
        l = sum(g['result']=='black_win' for g in games)
        print(f"V57 50局 {w}W {d}D {l}L winrate={w/50:.1%} score={(w+d/2)/50:.1%} "
              f"avgplies={sum(g['plies'] for g in games)/50:.1f} elapsed={round(time.time()-t0)}s")
        print(Counter(g['result']+'/'+g['reason'] for g in games))
    elif mode == 'review':
        games = json.load(open(os.path.join(BASE, 'results-skill3-v514.json')))
        sample = [games[i] for i in SAMPLE]
        with Pool(2) as pool: reviewed = pool.map(review_game, sample)
        reviewed.sort(key=lambda g: g['game_index'])
        json.dump(reviewed, open(os.path.join(BASE, 'review-skill3-v514-sample12.json'), 'w'),
                  ensure_ascii=False, indent=1)
        print('REVIEW sample12 done', round(time.time()-t0), 's')
