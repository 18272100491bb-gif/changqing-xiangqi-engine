#!/usr/bin/env python3
"""出口筛选（r42 黑方库，硬门）。

每个终端条目（深层末 ply + 壳层）配对回放：A 走书着，B 同局面咱引擎自己走；
之后红方皮卡鱼 d12 最优、黑方咱引擎缩预算，续 3 回合，皮卡鱼 d16 评终局。
A 终局比 B 差 >30cp 淘汰。书着=引擎缩预算首选时两线按构造相同，直接留
（但仍记录，抽样复核另跑）。

用法：screen_exits.py --entries entries.json --shard i/N --out out.jsonl --workers 4
entries.json: [entry,...]（build_blackbook 输出的 entries 值子集）
"""
import argparse, json, os, subprocess, sys, time
from multiprocessing import Pool

AP = argparse.ArgumentParser()
AP.add_argument('--entries', required=True)
AP.add_argument('--shard', default='0/1')
AP.add_argument('--out', required=True)
AP.add_argument('--workers', type=int, default=4)
AP.add_argument('--repo', default='.')
AP.add_argument('--pika', default=os.environ.get('PIKAFISH_BIN', 'Pikafish/src/pikafish'))
AP.add_argument('--engine-nodes', type=int, default=1500000)
AP.add_argument('--rounds', type=int, default=3)
AP.add_argument('--force-all', action='store_true', help='书着=引擎首选也回放（满预算复核用）')
A = AP.parse_args()
sys.path.insert(0, os.path.abspath(A.repo))
import engine_v516r as E  # noqa
_pika = None; _eng = None

class Pika:
    def __init__(self):
        self.p = subprocess.Popen([os.path.abspath(A.pika)], stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, text=True, bufsize=1,
            cwd=os.path.dirname(os.path.abspath(A.pika)))
        self.send('uci'); self.wait('uciok')
        for o in ('Threads value 1', 'Hash value 128'):
            self.send(f'setoption name {o}')
        self.send('isready'); self.wait('readyok')
    def send(self, s): self.p.stdin.write(s + '\n'); self.p.stdin.flush()
    def wait(self, t):
        L = []
        while True:
            l = self.p.stdout.readline()
            if not l: raise RuntimeError('pikafish died')
            L.append(l.strip())
            if t in l: return L
    def go(self, fen, depth):
        self.send('ucinewgame'); self.send('isready'); self.wait('readyok')
        self.send(f'position fen {fen} - - 0 1'); self.send(f'go depth {depth}')
        lines = self.wait('bestmove'); cp = None; mate = None
        for l in lines:
            a = l.split()
            if len(a) > 8 and a[0] == 'info' and 'score' in a and 'pv' in a:
                j = a.index('score')
                if a[j+1] == 'cp': cp, mate = int(a[j+2]), None
                else: mate = int(a[j+2]); cp = 10000 - abs(mate) * 10 if mate > 0 else -10000 + abs(mate) * 10
        best = lines[-1].split()[1] if len(lines[-1].split()) > 1 else None
        return best, cp

def init_worker():
    global _pika, _eng
    _pika = Pika()
    import cengine
    _eng = cengine.Engine(depth=99, time_limit=None, tt_mode='flat', mate_scan=True,
        use_book=False, node_budget=6049792, tmfix=True, qsfix=True, lazyeval=False,
        rootfix=True, rootreserve=False, nnue=True, nnue_weights='small-net1.bin',
        nnue_incremental=True)
    _eng._mod = cengine

def apply(fen, uci):
    b, turn = E.parse_fen(fen)
    f, t = E.uci_to_move(uci); b[t] = b[f]; b[f] = None
    return E.to_fen(b, 'b' if turn == 'r' else 'r')

def engine_black(fen):
    b, _ = E.parse_fen(fen)
    if not E.legal_moves(b, 'b'): return None
    m, s = _eng.best_move(list(b), 'b', max_nodes=A.engine_nodes)
    return _eng._mod.move_to_uci(m) if m else None

def rollout(fen, first_black):
    """黑先走 first_black，然后 rounds 个（红 d12，黑引擎），终局红行棋 d16 评。"""
    seq = [first_black]; fen = apply(fen, first_black)
    for _ in range(A.rounds):
        b, _ = E.parse_fen(fen)
        if not E.legal_moves(b, 'r'): return seq, 9000, fen   # 红无着，黑胜
        red, _ = _pika.go(fen, 12)
        if not red or red == '(none)': return seq, 9000, fen
        seq.append(red); fen = apply(fen, red)
        blk = engine_black(fen)
        if not blk: return seq, -9000, fen
        seq.append(blk); fen = apply(fen, blk)
    _, cp_red = _pika.go(fen, 16)
    return seq, -cp_red, fen   # 黑视角

def screen(entry):
    t0 = time.time()
    out = {'fen': entry['fen'], 'opening': entry['opening'], 'ply': entry['ply'],
           'shell': bool(entry.get('shell')), 'prob': entry['prob'],
           'book_move': entry['book_move'], 'engine_move_build': entry.get('engine_move'),
           'cp_black': entry['cp_black'], 'moves': entry['moves']}
    # 引擎首选按筛选预算现算（接手时改的，前任版拿建库 90 万节点那手充
    # B 线、还据此判同着免筛——150 万下引擎可能已改主意，免筛会漏掉
    # 真分歧。prereg 写的是回放缩预算 150 万，这么改才对得上。）
    eng_move = engine_black(entry['fen'])
    if entry['book_move'] == eng_move and not A.force_all:
        out.update({'engine_move': eng_move, 'verdict': 'keep_same_move',
                    'seconds': round(time.time() - t0, 1)}); return out
    out['engine_move'] = eng_move
    if not eng_move:
        out['verdict'] = 'keep_no_engine_move'; return out
    seq_a, cp_a, _ = rollout(entry['fen'], entry['book_move'])
    seq_b, cp_b, _ = rollout(entry['fen'], eng_move)
    out.update({'seq_book': seq_a, 'cp_book': cp_a, 'seq_engine': seq_b, 'cp_engine': cp_b,
                'diff_cp': cp_a - cp_b,
                'verdict': 'prune' if cp_a - cp_b < -30 else 'keep',
                'seconds': round(time.time() - t0, 1)})
    return out

def main():
    entries = json.load(open(A.entries))
    i, n = (int(x) for x in A.shard.split('/'))
    mine = entries[i::n]
    print(f'shard {i}/{n}: {len(mine)} entries', flush=True)
    done = 0
    with Pool(A.workers, initializer=init_worker) as pool, open(A.out, 'w') as f:
        for r in pool.imap_unordered(screen, mine, chunksize=1):
            f.write(json.dumps(r, ensure_ascii=False) + '\n'); f.flush()
            done += 1
            if done % 50 == 0: print(done, '/', len(mine), flush=True)
    print('DONE', done)

if __name__ == '__main__':
    main()
