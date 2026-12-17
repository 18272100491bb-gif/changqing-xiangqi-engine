#!/usr/bin/env python3
"""R41 黑方开局应招核验: 四开局第一手, Pikafish d16/d20。
亏分口径与 forensics 扫分逐字一致: 走前局面深度D最优分(黑视角)
减 实走后局面深度D对方最优分取负(黑视角)。Threads1, 每局面新对局协议。
另报 MultiPV 不用; 正招稳定性看 d16/d20 bestmove 是否一致。
环境变量 OPENING 指定单个开局(分片并行), 缺省全跑。"""
import json, os, subprocess, time

START = "rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C5C1/9/RNBAKABNR w"
PLAYED = {'g3g4': 'h7h3', 'c3c4': 'b7e7', 'h2e2': 'b7e7', 'b2e2': 'b7e7'}
PF = os.path.join(os.getcwd(), 'Pikafish', 'src', 'pikafish')

def parse_fen(fen):
    p = fen.split(); b = [None]*90
    for y, row in enumerate(p[0].split('/')):
        x = 0
        for ch in row:
            if ch.isdigit(): x += int(ch)
            else: b[y*9+x] = ch; x += 1
    return b

def to_fen(b, t):
    rows = []
    for y in range(10):
        row = ''; e = 0
        for x in range(9):
            p = b[y*9+x]
            if p is None: e += 1
            else:
                if e: row += str(e); e = 0
                row += p
        if e: row += str(e)
        rows.append(row)
    return '/'.join(rows) + (' w' if t == 'r' else ' b')

def sq(s): return (9-int(s[1]))*9 + (ord(s[0])-97)
def apply(b, m):
    b = list(b); fr, to = sq(m[:2]), sq(m[2:4]); b[to] = b[fr]; b[fr] = None; return b

class PFish:
    def __init__(self):
        self.p = subprocess.Popen([PF], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  text=True, bufsize=1, cwd=os.path.dirname(PF))
        self.send('uci'); self.wait('uciok')
        self.send('setoption name Threads value 1')
        self.send('setoption name Hash value 256')
        self.send('isready'); self.wait('readyok')
    def send(self, s): self.p.stdin.write(s+'\n'); self.p.stdin.flush()
    def wait(self, t):
        while True:
            l = self.p.stdout.readline()
            if not l: raise RuntimeError('pf exited')
            if t in l: return l
    def eval(self, fen, depth):
        self.send('ucinewgame'); self.send('setoption name Clear Hash')
        self.send('isready'); self.wait('readyok')
        self.send(f'position fen {fen}'); self.send(f'go depth {depth}')
        cp = mate = None; pv = []; ld = 0; nodes = 0
        while True:
            l = self.p.stdout.readline()
            if not l: raise RuntimeError('pf mid')
            if l.startswith('info') and ' score ' in l and ' pv ' in l:
                a = l.split()
                try:
                    d = int(a[a.index('depth')+1]); i = a.index('score')
                    k = a[i+1]; v = int(a[i+2])
                except Exception: continue
                if d >= ld:
                    ld = d; cp, mate = (v, None) if k == 'cp' else (None, v)
                    pv = a[a.index('pv')+1:][:10]
                    if 'nodes' in a: nodes = int(a[a.index('nodes')+1])
            if l.startswith('bestmove'):
                best = l.split()[1]; break
        return {'cp_stm': cp, 'mate_stm': mate, 'bestmove': best, 'pv': pv,
                'depth': ld, 'nodes': nodes}

if __name__ == '__main__':
    only = os.environ.get('OPENING')
    pf = PFish(); out = {}
    for op, played in PLAYED.items():
        if only and op != only: continue
        b1 = apply(parse_fen(START), op)          # 黑 to move
        fen_before = to_fen(b1, 'b')
        fen_after = to_fen(apply(b1, played), 'r')
        rec = {'opening': op, 'played': played, 'fen_before': fen_before,
               'fen_after_played': fen_after}
        for d in (16, 20):
            t0 = time.time()
            before = pf.eval(fen_before, d)        # cp 黑视角
            after = pf.eval(fen_after, d)          # cp 红视角
            # 正招后局面也扫, 验 PV 分自洽
            fen_best = to_fen(apply(b1, before['bestmove']), 'r')
            after_best = pf.eval(fen_best, d)
            rec[f'd{d}'] = {
                'before': before, 'after_played': after,
                'fen_after_best': fen_best, 'after_best': after_best,
                'loss_cp': before['cp_stm'] - (-after['cp_stm']),
                'best_rescan_cp_black': -after_best['cp_stm'],
                'seconds': round(time.time()-t0, 1)}
            print(op, d, 'best', before['bestmove'], 'loss', rec[f'd{d}']['loss_cp'],
                  rec[f'd{d}']['seconds'], 's', flush=True)
        out[op] = rec
    pf.send('quit')
    fn = f"opening-probe-r41-{only or 'all'}.json"
    json.dump(out, open(fn, 'w'), indent=1, ensure_ascii=False)
    print('wrote', fn)
