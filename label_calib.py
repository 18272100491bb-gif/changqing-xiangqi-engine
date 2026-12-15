#!/usr/bin/env python3
"""第三十二轮：校准集打标。calib-positions.json 逐局面 Pikafish depth16
（红方视角 cp）；depth16 出 mate 或 |cp|>=1200 的局面 depth20 复核并存。
分片 LABEL_SHARD_INDEX/TOTAL，每 100 局原子落盘 calib-labels-shardK.json，可续跑。
"""
import json, os, subprocess, sys

BASE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(BASE, 'Pikafish/src/pikafish')
DEPTH, RECHECK, BIGCP = 16, 20, 1200


class PikaFen:
    def __init__(self):
        self.p = subprocess.Popen([BIN], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True, bufsize=1,
                                  cwd=os.path.join(BASE, 'Pikafish/src'))
        self.send('uci'); self.wait('uciok')
        self.send('setoption name Threads value 1')
        self.send('setoption name Hash value 128')
        self.send('isready'); self.wait('readyok')

    def send(self, s):
        self.p.stdin.write(s + '\n'); self.p.stdin.flush()

    def wait(self, token):
        lines = []
        while True:
            line = self.p.stdout.readline()
            if not line:
                raise RuntimeError('pikafish exited')
            lines.append(line.strip())
            if token in line:
                return lines

    def search_fen(self, fen, depth):
        self.send(f'position fen {fen}')
        self.send(f'go depth {depth}')
        lines = self.wait('bestmove')
        best = lines[-1].split()[1]
        score, maxd = None, -1
        for l in lines:
            if l.startswith('info depth') and ' score ' in l:
                toks = l.split()
                d = int(toks[2])
                if 'multipv' in toks and int(toks[toks.index('multipv') + 1]) != 1:
                    continue
                si = toks.index('score')
                if d >= maxd:
                    maxd = d
                    score = {'type': toks[si + 1], 'value': int(toks[si + 2])}
        return best, score, maxd

    def close(self):
        try:
            self.send('quit'); self.p.wait(timeout=5)
        except Exception:
            self.p.kill()


def to_red(score, side):
    v = score['value']
    cp = (10000 - 10 * abs(v)) * (1 if v > 0 else -1) if score['type'] == 'mate' else v
    return cp if side == 'r' else -cp


def main():
    si = int(os.environ.get('LABEL_SHARD_INDEX', '0'))
    st = int(os.environ.get('LABEL_SHARD_TOTAL', '1'))
    pos = json.load(open(os.path.join(BASE, os.environ.get('CALIB_POS', 'calib-positions.json'))))
    mine = [p for i, p in enumerate(pos) if i % st == si]
    tag = os.environ.get('CALIB_TAG', '')
    out_fn = os.path.join(BASE, f'calib-labels-{tag}shard{si}.json' if tag else f'calib-labels-shard{si}.json')
    done = {}
    if os.path.exists(out_fn):
        for r in json.load(open(out_fn)):
            done[r['fen']] = r
    pk = PikaFen()
    out = []
    try:
        for k, p in enumerate(mine):
            if p['fen'] in done:
                out.append(done[p['fen']]); continue
            best, score, dreached = pk.search_fen(p['fen'], DEPTH)
            rec = {'fen': p['fen'], 'side': p['side'], 'phase': p['phase'],
                   'total_big': p['total_big'], 'ply': p['ply'],
                   'best16': best, 'depth16': dreached,
                   'type16': score['type'] if score else None,
                   'value16': score['value'] if score else None,
                   'cp_red16': to_red(score, p['side']) if score else None}
            if score and (score['type'] == 'mate' or abs(rec['cp_red16']) >= BIGCP):
                b20, s20, d20 = pk.search_fen(p['fen'], RECHECK)
                rec.update({'best20': b20, 'depth20': d20,
                            'type20': s20['type'] if s20 else None,
                            'value20': s20['value'] if s20 else None,
                            'cp_red20': to_red(s20, p['side']) if s20 else None})
            out.append(rec)
            if len(out) % 100 == 0:
                tmp = out_fn + f'.tmp{os.getpid()}'
                json.dump(out, open(tmp, 'w'), ensure_ascii=False)
                os.replace(tmp, out_fn)
                print(f'shard{si}: {len(out)}/{len(mine)}', flush=True)
    finally:
        tmp = out_fn + f'.tmp{os.getpid()}'
        json.dump(out, open(tmp, 'w'), ensure_ascii=False)
        os.replace(tmp, out_fn)
        pk.close()
    print(f'shard{si} done {len(out)}', flush=True)


if __name__ == '__main__':
    main()
