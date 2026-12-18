#!/usr/bin/env python3
"""r44 红库：从 r43_book.py 逐字沿用 screen/expand/probe，另加 exitdiag。

引擎写死为 master 8be9e58 默认（根层修复+网络v2+银行+借钱式难棋延长），
r43 版缺的 bank_ext_fix 这里显式开；搜索线 use_book/black_book/red_book 全关。

银行语义按真实对局：书着不挣银行额度，第一手搜索从零余额开始；
引擎线第一手搜索的余额带进后续。每个局面、每条线都显式重置，
不许 worker 上一个局面的余额漏进来（r42 版没银行，不存在这事）。
"""
import argparse, collections, json, os, subprocess, sys, time
from multiprocessing import Pool

AP = argparse.ArgumentParser()
AP.add_argument('mode', choices=['screen', 'expand', 'probe', 'exitdiag'])
AP.add_argument('--entries'); AP.add_argument('--book')
AP.add_argument('--shard', default='0/1'); AP.add_argument('--out', required=True)
AP.add_argument('--workers', type=int, default=4)
AP.add_argument('--repo', default='.')
AP.add_argument('--pika', default='Pikafish/src/pikafish')
AP.add_argument('--elo-bin', default='pika-elo/pikafish')
AP.add_argument('--engine-nodes', type=int, default=1500000)
AP.add_argument('--side', default='b'); AP.add_argument('--opening', default='g3g4')
AP.add_argument('--sims', type=int, default=200)
AP.add_argument('--iters', type=int, default=3)
AP.add_argument('--max-ply', type=int, default=18)
AP.add_argument('--openings', default=None)
A = AP.parse_args()
sys.path.insert(0, os.path.abspath(A.repo))
import engine_v516r as E  # noqa
OTHER = {'r': 'b', 'b': 'r'}
_pika = _eng = _opp = None
_BOOK = {}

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
            if not l: raise RuntimeError('uci died')
            L.append(l.strip())
            if t in l: return L
    def go_fen(self, fen, cmd):
        self.send('ucinewgame'); self.send('isready'); self.wait('readyok')
        self.send(f'position fen {fen} - - 0 1'); self.send(cmd)
        return self.wait('bestmove')
    def best(self, fen, depth):
        lines = self.go_fen(fen, f'go depth {depth}'); cp = None
        for l in lines:
            a = l.split()
            if len(a) > 8 and a[0] == 'info' and 'score' in a and 'pv' in a:
                j = a.index('score')
                if a[j+1] == 'cp': cp = int(a[j+2])
                else:
                    m = int(a[j+2]); cp = 10000-abs(m)*10 if m > 0 else -10000+abs(m)*10
        return (lines[-1].split()[1] if len(lines[-1].split()) > 1 else None), cp
    def multipv(self, fen, depth=16):
        out = {}
        for l in self.go_fen(fen, f'go depth {depth}'):
            a = l.split()
            if len(a) > 10 and a[0] == 'info' and 'multipv' in a and 'pv' in a and 'score' in a:
                j = a.index('score'); k = a.index('pv')
                if a[j+1] != 'cp': continue
                out[int(a[a.index('multipv')+1])] = (a[k+1], int(a[j+2]))
        return [out[k] for k in sorted(out)]
    def elo_move(self, moves):
        self.send('position startpos moves ' + ' '.join(moves))
        self.send('go movetime 1000')
        return self.wait('bestmove')[-1].split()[1]

def init_worker(book=None, need_opp=False, multipv=False):
    global _pika, _eng, _opp, _BOOK
    _BOOK = book or {}
    opts = {'Threads': 1, 'Hash': 128}
    if multipv: opts['MultiPV'] = 8
    _pika = UCI(A.pika, opts)
    if need_opp:
        _opp = UCI(A.elo_bin, {'Threads': 1, 'Hash': 128,
                                'UCI_LimitStrength': 'true', 'UCI_Elo': 1800})
    import cengine
    # master 8be9e58 默认逐项写死，默认再变也不静默漂移。bank_ext_fix
    # 是 r43 翻默认时才有的，r43 版流水线没有这一项，这里显式开。
    # use_book/black_book/red_book 全关：搜索线不能查书。
    _eng = cengine.Engine(depth=99, time_limit=None, tt_mode='flat', mate_scan=True,
        use_book=False, node_budget=6049792, tmfix=True, qsfix=True, lazyeval=False,
        rootfix=True, rootreserve=False, nnue=True, nnue_weights='small-net2.bin',
        nnue_incremental=True, nnue_v2=True, node_bank=True, rep_split=False,
        bank_ext_fix=True, black_book=False, red_book=False)
    _eng._mod = cengine

def apply(fen, uci):
    b, turn = E.parse_fen(fen)
    f, t = E.uci_to_move(uci); b[t] = b[f]; b[f] = None
    return E.to_fen(b, OTHER[turn])

def apply_b(b, u):
    f, t = E.uci_to_move(u); b[t] = b[f]; b[f] = None; return b

def engine_move(fen, side, nodes=None):
    b, _ = E.parse_fen(fen)
    if not E.legal_moves(b, side): return None
    m, s = _eng.best_move(list(b), side, max_nodes=nodes or A.engine_nodes)
    return _eng._mod.move_to_uci(m) if m else None

# ---------- screen ----------
def rollout(fen, first, side):
    seq = [first]; fen = apply(fen, first)
    for _ in range(3):
        b, _ = E.parse_fen(fen)
        if not E.legal_moves(b, OTHER[side]): return seq, 9000
        op, _ = _pika.best(fen, 12)
        if not op or op == '(none)': return seq, 9000
        seq.append(op); fen = apply(fen, op)
        mine = engine_move(fen, side)
        if not mine: return seq, -9000
        seq.append(mine); fen = apply(fen, mine)
    _, cp_opp = _pika.best(fen, 16)
    return seq, -cp_opp

def screen_one(e):
    t0 = time.time(); side = e.get('side', 'b')
    out = {k: e.get(k) for k in ('fen', 'opening', 'ply', 'shell', 'prob',
           'book_move', 'cp_black', 'moves', 'terminal_kind', 'source', 'n_seen')}
    out['side'] = side
    _eng._bank = 0
    eng = engine_move(e['fen'], side)
    bank_after_first = _eng._bank
    out['engine_move'] = eng
    if e['book_move'] == eng:
        out.update(verdict='keep_same_move', seconds=round(time.time()-t0, 1)); return out
    if not eng:
        out['verdict'] = 'keep_no_engine_move'; return out
    _eng._bank = 0                      # 书线：书着不挣额度
    seq_a, cp_a = rollout(e['fen'], e['book_move'], side)
    bank_a = _eng._bank
    _eng._bank = bank_after_first       # 引擎线：第一手的余额带下去
    seq_b, cp_b = rollout(e['fen'], eng, side)
    out.update(seq_book=seq_a, cp_book=cp_a, seq_engine=seq_b, cp_engine=cp_b,
               diff_cp=cp_a-cp_b, bank_book_end=bank_a, bank_engine_end=_eng._bank,
               verdict='prune' if cp_a-cp_b < -30 else 'keep',
               seconds=round(time.time()-t0, 1))
    return out

# ---------- simulate / expand ----------
def simulate(task):
    opening, idx, side = task
    _opp.send('ucinewgame'); _opp.send('isready'); _opp.wait('readyok')
    moves = [opening]; b, _ = E.parse_fen(E.START_FEN); apply_b(b, opening)
    hits = 0
    # side=b: 开局着是红方强制首着，黑查书；side=r: g3g4 是咱首着，
    # 黑方限强先应，红查书。
    while True:
        turn = 'r' if len(moves) % 2 == 0 else 'b'
        if len(moves) >= A.max_ply:
            return {'opening': opening, 'moves': moves, 'book_moves': hits,
                    'exit_ply': len(moves)+1, 'exit_reason': 'max_ply',
                    'exit_fen': E.to_fen(b, turn)}
        if turn == side:
            fen = E.to_fen(b, side); u = _BOOK.get(fen)
            if u is None or E.uci_to_move(u) not in E.legal_moves(b, side):
                return {'opening': opening, 'moves': moves, 'book_moves': hits,
                        'exit_ply': len(moves)+1,
                        'exit_reason': 'out_of_book' if u is None else 'illegal',
                        'exit_fen': fen}
            hits += 1
        else:
            if not E.legal_moves(b, turn):
                return {'opening': opening, 'moves': moves, 'book_moves': hits,
                        'exit_ply': len(moves)+1, 'exit_reason': 'opp_no_moves',
                        'exit_fen': E.to_fen(b, turn)}
            u = _opp.elo_move(moves)
        moves.append(u); apply_b(b, u)

def eval_node(node):
    """满血皮卡鱼 d16 MultiPV8 + 咱引擎首选兼容规则（15cp 内选引擎那手）。"""
    cands = _pika.multipv(node['fen'], 16)
    if not cands: return None
    _eng._bank = 0
    eng = engine_move(node['fen'], node['side'], nodes=1200000)
    best = cands[0][1]; chosen, src = cands[0], 'pika_best'
    for c in cands:
        if c[0] == eng and best - c[1] <= 15:
            chosen, src = c, ('pika_best' if c is cands[0] else 'engine_compat'); break
    return {**node, 'book_move': chosen[0], 'cp_black': chosen[1], 'best_cp': best,
            'source': src, 'engine_move_build': eng,
            'cands': [list(c) for c in cands]}

def load_book():
    if A.side == 'r' and not A.book:
        return {fen: E.move_to_uci(m) for fen, m in E.BOOK.items()}
    d = json.load(open(A.book))
    return dict(d['moves'] if 'moves' in d else d)

def run_sims(book, openings, sims, side):
    tasks = [(op, i, side) for op in openings for i in range(sims)]
    with Pool(A.workers, initializer=init_worker,
              initargs=(book, True, False)) as p:
        return p.map(simulate, tasks)

def summarize(sims):
    out = {}
    for op in sorted({s['opening'] for s in sims}):
        ss = [s for s in sims if s['opening'] == op]
        out[op] = {'n': len(ss),
            'book_moves_mean': round(sum(s['book_moves'] for s in ss)/len(ss), 2),
            'reach_ply10_pct': round(100*sum(s['exit_ply'] > 10 for s in ss)/len(ss), 1),
            'reach_ply20_pct': round(100*sum(s['exit_ply'] > 20 for s in ss)/len(ss), 1),
            'exit_ply_dist': dict(sorted(collections.Counter(s['exit_ply'] for s in ss).items())),
            'reasons': dict(collections.Counter(s['exit_reason'] for s in ss))}
    return out

# ---------- exitdiag ----------
def diag_one(node):
    """出口局面的「接得住」：引擎满预算自己下三手（银行从零，书着没挣过
    额度），对手皮卡鱼 d12 回招（screen 同口径），每手拿 d16 正招量亏分。
    drop3 = 出口分 - 第三手之后的分，含对手 d12 的强度，跨线比才有意义；
    losses 是纯咱引擎的账，不含对手。"""
    side = node['side']; fen = node['fen']
    _eng._bank = 0
    _, cp0 = _pika.best(fen, 16)
    losses, cps, seq = [], [cp0], []
    best_cp = cp0
    for r in range(3):
        if r:
            _, best_cp = _pika.best(fen, 16)
        mine = engine_move(fen, side)
        if not mine: break
        seq.append(mine); fen = apply(fen, mine)
        _, cp_opp = _pika.best(fen, 16)
        losses.append(best_cp - (-cp_opp)); cps.append(-cp_opp)
        if r == 2: break
        b, _ = E.parse_fen(fen)
        if not E.legal_moves(b, OTHER[side]): break
        op, _ = _pika.best(fen, 12)
        if not op or op == '(none)': break
        seq.append(op); fen = apply(fen, op)
    return {**node, 'exit_cp': cp0, 'losses': losses, 'cps': cps, 'seq': seq,
            'drop3': (cp0 - cps[-1]) if len(cps) == 4 else None,
            'bank_end': _eng._bank}


def main():
    if A.mode == 'screen':
        entries = json.load(open(A.entries))
        i, n = (int(x) for x in A.shard.split('/')); mine = entries[i::n]
        print(f'screen {i}/{n}: {len(mine)} entries nodes={A.engine_nodes}', flush=True)
        done = 0
        with Pool(A.workers, initializer=init_worker) as p, open(A.out, 'w') as f:
            for r in p.imap_unordered(screen_one, mine, chunksize=1):
                f.write(json.dumps(r, ensure_ascii=False) + '\n'); f.flush(); done += 1
                if done % 50 == 0: print(done, '/', len(mine), flush=True)
        print('DONE', done); return

    book = load_book(); base_n = len(book)
    if A.mode == 'exitdiag':
        sims = run_sims(book, [A.opening], A.sims, A.side)
        exits = {}
        for x in sims:
            if x['exit_reason'] != 'out_of_book': continue
            e = exits.setdefault(x['exit_fen'], {'fen': x['exit_fen'], 'side': A.side,
                'opening': A.opening, 'exit_ply': x['exit_ply'],
                'book_moves': x['book_moves'], 'weight': 0, 'moves': x['moves']})
            e['weight'] += 1
        nodes = list(exits.values())
        print(f"exitdiag {A.opening}: {len(sims)} sims, {len(nodes)} unique exits, "
              f"non-exit {len(sims)-sum(e['weight'] for e in nodes)}", flush=True)
        with Pool(A.workers, initializer=init_worker) as p:
            rows = p.map(diag_one, nodes)
        json.dump({'side': A.side, 'opening': A.opening, 'sims_n': len(sims),
                   'summary': summarize(sims), 'rows': rows,
                   'non_exit': len(sims)-sum(e['weight'] for e in nodes)},
                  open(A.out, 'w'), ensure_ascii=False)
        print('DONE', len(rows)); return
    if A.mode == 'probe':
        ops = (A.openings or A.opening).split(',')
        sims = run_sims(book, ops, A.sims, A.side)
        # 出口分：满血 d16，咱视角
        with Pool(A.workers, initializer=init_worker) as p:
            cps = p.map(exit_cp, [(s['exit_fen'], A.side) if s['exit_reason'] == 'out_of_book'
                                  else None for s in sims])
        for s, c in zip(sims, cps): s['exit_cp_ours'] = c
        summ = summarize(sims)
        for op, v in summ.items():
            c = [s['exit_cp_ours'] for s in sims if s['opening'] == op and s['exit_cp_ours'] is not None]
            v['exit_cp_mean'] = round(sum(c)/len(c), 1) if c else None
        json.dump({'summary': summ, 'sims': sims, 'book_n': base_n},
                  open(A.out, 'w'), ensure_ascii=False)
        print(json.dumps(summ, ensure_ascii=False)); return

    # expand: 迭代补洞。限强对手实走 -> 出书局面 -> 满血定着入书 -> 再模拟。
    new_entries, rounds = [], []
    for it in range(A.iters):
        sims = run_sims(book, [A.opening], A.sims, A.side)
        exits = collections.Counter()
        rep = {}
        for s in sims:
            if s['exit_reason'] == 'out_of_book':
                exits[s['exit_fen']] += 1; rep[s['exit_fen']] = s
        rounds.append({'iter': it, **summarize(sims)[A.opening],
                       'unique_exits': len(exits)})
        print(rounds[-1], flush=True)
        nodes = [{'fen': fen, 'moves': rep[fen]['moves'], 'opening': A.opening,
                  'side': A.side, 'ply': rep[fen]['exit_ply'],
                  'prob': round(n/A.sims, 4), 'n_seen': n, 'iter': it,
                  'terminal_kind': 'hole_patch'} for fen, n in exits.items()]
        with Pool(A.workers, initializer=init_worker, initargs=({}, False, True)) as p:
            done = [d for d in p.map(eval_node, nodes) if d]
        for d in done:
            if d['fen'] not in book:
                book[d['fen']] = d['book_move']; new_entries.append(d)
        print(f'iter {it}: +{len(done)} entries, book {len(book)}', flush=True)
    json.dump({'side': A.side, 'opening': A.opening, 'base_n': base_n,
               'rounds': rounds, 'new_entries': new_entries},
              open(A.out, 'w'), ensure_ascii=False)
    print('DONE new', len(new_entries))

def exit_cp(arg):
    if arg is None: return None
    fen, side = arg
    _, cp = _pika.best(fen, 16)   # 出书局面是咱行棋，d16 分即咱视角
    return cp

if __name__ == '__main__':
    main()
