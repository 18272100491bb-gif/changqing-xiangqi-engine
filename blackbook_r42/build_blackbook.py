#!/usr/bin/env python3
"""黑方深开局库建树（r42）。

黑着：满血皮卡鱼 d16 MultiPV8；咱引擎缩预算首选在最优 15cp 内则选引擎那手
（兼容规则，理由见 prereg）。红着：MultiPV8 中 90cp 内候选 + 天梯实战应着，
按估计到达概率分层截断——高概率进深层继续展开，次一档只补一手黑应招（壳层），
其余丢弃。FEN 键合并换序。

用法：build_blackbook.py --roots roots.json --caps '{"6":60,...}' --out tree.json
      --workers 4 [--max-ply 16] [--observed observed-red.json] [--repo .]
roots.json: [{"fen":黑方行棋FEN,"moves":[...],"prob":0.25,"opening":"h2e2"}]
caps 的键是黑着 ply（2/4/.../16），值是该层深层节点上限（壳层另按 shell-frac）。
"""
import argparse, json, math, os, subprocess, sys, time
from multiprocessing import Pool

AP = argparse.ArgumentParser()
AP.add_argument('--roots', required=True)
AP.add_argument('--caps', required=True)
AP.add_argument('--out', required=True)
AP.add_argument('--workers', type=int, default=4)
AP.add_argument('--max-ply', type=int, default=16)
AP.add_argument('--observed', default=None)
AP.add_argument('--repo', default='.')
AP.add_argument('--pika', default=os.environ.get('PIKAFISH_BIN', 'Pikafish/src/pikafish'))
AP.add_argument('--depth', type=int, default=16)
AP.add_argument('--engine-nodes', type=int, default=1200000)
AP.add_argument('--compat-cp', type=int, default=15)
AP.add_argument('--red-window-cp', type=int, default=90)
AP.add_argument('--shell-frac', type=float, default=0.7)
A = AP.parse_args()
sys.path.insert(0, os.path.abspath(A.repo))
import engine_v516r as E  # noqa

OBS = json.load(open(A.observed)) if A.observed else {}
_pika = None; _eng = None

class Pika:
    def __init__(self):
        self.p = subprocess.Popen([os.path.abspath(A.pika)], stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, text=True, bufsize=1,
            cwd=os.path.dirname(os.path.abspath(A.pika)))
        self.send('uci'); self.wait('uciok')
        for o in ('Threads value 1', 'Hash value 128', 'MultiPV value 8'):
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
    def multipv(self, fen, depth):
        self.send('ucinewgame'); self.send('isready'); self.wait('readyok')
        self.send(f'position fen {fen} - - 0 1')
        self.send(f'go depth {depth}')
        out = {}
        for l in self.wait('bestmove'):
            a = l.split()
            if len(a) > 10 and a[0] == 'info' and 'multipv' in a and 'pv' in a and 'score' in a:
                j = a.index('score'); k = a.index('pv')
                if a[j+1] != 'cp': continue
                out[int(a[a.index('multipv')+1])] = (a[k+1], int(a[j+2]), a[k+1:k+7])
        return [out[k] for k in sorted(out)]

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

def eval_black(node):
    """黑方节点：皮卡鱼候选 + 咱引擎首选，套兼容规则选书着。"""
    cands = _pika.multipv(node['fen'], A.depth)
    if not cands: return {**node, 'error': 'no_cands'}
    b, _ = E.parse_fen(node['fen'])
    m, s = _eng.best_move(list(b), 'b', max_nodes=A.engine_nodes)
    eng_move = _eng._mod.move_to_uci(m) if m else None
    best_cp = cands[0][1]
    chosen, source = cands[0], 'pika_best'
    for c in cands:
        if c[0] == eng_move and best_cp - c[1] <= A.compat_cp:
            chosen, source = c, ('pika_best' if c is cands[0] else 'engine_compat')
            break
    return {**node, 'book_move': chosen[0], 'cp_black': chosen[1],
            'best_cp': best_cp, 'source': source, 'engine_move': eng_move,
            'engine_cp_loss': next((best_cp - c[1] for c in cands if c[0] == eng_move), None),
            'cands': [[c[0], c[1]] for c in cands], 'pv': chosen[2]}

def eval_red(node):
    cands = _pika.multipv(node['fen'], A.depth)
    return {**node, 'cands': [[c[0], c[1]] for c in cands]}

def main():
    caps = {int(k): v for k, v in json.loads(A.caps).items()}
    roots = json.load(open(A.roots))
    entries = {}          # fen -> black entry
    stats = []
    current = {}
    for r in roots:
        current.setdefault(r['fen'], r)
    current = list(current.values())
    pool = Pool(A.workers, initializer=init_worker)
    ply = len(current[0]['moves']) + 1
    while current and ply <= A.max_ply:
        t0 = time.time()
        done = pool.map(eval_black, current, chunksize=2)
        deep = []
        for d in done:
            if 'error' in d: continue
            d['ply'] = ply
            old = entries.get(d['fen'])
            if old is None or (old.get('shell') and not d.get('shell')):
                entries[d['fen']] = d
            if not d.get('shell') and ply < A.max_ply:
                deep.append(d)
        st = {'ply': ply, 'black_nodes': len(done),
              'shell': sum(bool(d.get('shell')) for d in done),
              'compat': sum(d.get('source') == 'engine_compat' for d in done),
              'seconds': round(time.time() - t0)}
        stats.append(st); print(st, flush=True)
        if ply >= A.max_ply or not deep: break
        # 红方节点
        reds = {}
        for d in deep:
            fen = apply(d['fen'], d['book_move'])
            if fen in reds: reds[fen]['prob'] += d['prob']
            else: reds[fen] = {'fen': fen, 'moves': d['moves'] + [d['book_move']],
                               'prob': d['prob'], 'opening': d['opening']}
        reds = pool.map(eval_red, list(reds.values()), chunksize=2)
        children = {}
        for r in reds:
            if not r['cands']: continue
            best = r['cands'][0][1]
            obs = OBS.get(r['fen'], {})
            obs_n = sum(obs.values())
            cands = {u: best - cp for u, cp in r['cands'] if best - cp <= A.red_window_cp}
            for u in obs:  # 实战应着哪怕没进 MultiPV8 也收，亏分按窗边记
                cands.setdefault(u, A.red_window_cp - 10)
            legal = None
            weights = {}
            for u, loss in cands.items():
                w = math.exp(-max(loss, 0) / 28.0)
                if obs_n: w *= 1 + 3.0 * obs.get(u, 0) / obs_n
                weights[u] = w
            tot = sum(weights.values()) or 1
            for u, w in weights.items():
                try: fen = apply(r['fen'], u)
                except Exception: continue
                if fen in entries: continue
                p = r['prob'] * w / tot
                if fen in children:
                    children[fen]['prob'] += p
                else:
                    children[fen] = {'fen': fen, 'moves': r['moves'] + [u], 'prob': p,
                                     'opening': r['opening'], 'red_loss_cp': cands[u]}
        nxt_ply = ply + 2
        ranked = sorted(children.values(), key=lambda x: -x['prob'])
        cap = caps.get(nxt_ply, 10**9)
        shell_cap = int(cap * A.shell_frac)
        deep_next, shell_next = ranked[:cap], ranked[cap:cap + shell_cap]
        for s in shell_next: s['shell'] = True
        stats[-1].update({'red_nodes': len(reds), 'children': len(ranked),
                          'kept_deep': len(deep_next), 'kept_shell': len(shell_next),
                          'prob_deep': round(sum(x['prob'] for x in deep_next), 4),
                          'prob_shell': round(sum(x['prob'] for x in shell_next), 4),
                          'prob_dropped': round(sum(x['prob'] for x in ranked[cap+shell_cap:]), 4)})
        print(' ->', stats[-1], flush=True)
        current = deep_next + shell_next
        ply = nxt_ply
        json.dump({'entries': entries, 'stats': stats}, open(A.out, 'w'), ensure_ascii=False)
    json.dump({'entries': entries, 'stats': stats,
               'config': {k: getattr(A, k) for k in ('depth','engine_nodes','compat_cp','red_window_cp','shell_frac','max_ply')}},
              open(A.out, 'w'), ensure_ascii=False)
    print('DONE entries', len(entries), flush=True)

if __name__ == '__main__':
    main()
