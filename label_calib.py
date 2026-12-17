#!/usr/bin/env python3
"""第三十二轮：校准集打标。calib-positions.json 逐局面 Pikafish depth16
（红方视角 cp）；depth16 出 mate 或 |cp|>=1200 的局面 depth20 复核并存。
分片 LABEL_SHARD_INDEX/TOTAL，每 100 局原子落盘 calib-labels-shardK.json，可续跑。

协议修订（第三十九轮，方案 A 标签去上下文）：默认每次搜索前发
ucinewgame + Clear Hash 并等 readyok，使标签成为局面的纯函数、
与进程内前任局面及分片方式无关。第三十二轮旧协议全程共用一个进程、
从不清 TT，标签带 TT 残留（中位漂移 ±11cp），CircleCI 验签因此
51/60 局面对不上（诊断见 pikafish-training/round39/cci-label-diagnosis.md）。
环境变量 LABEL_FRESH_GAME=0 可复现旧行为（仅供取证备查），默认 1。
"""
import json, os, subprocess, sys

BASE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(BASE, 'Pikafish/src/pikafish')
# 第四十轮试点扩展：深度与复核可经环境变量覆盖，默认与三十二/三十九
# 轮口径逐字一致（DEPTH=16、复核开）。试点用 LABEL_DEPTH=10 +
# LABEL_RECHECK=0 打浅标签；字段名按深度参数化，默认深度下键名
# 与旧产物完全相同（best16/cp_red16 等）。
DEPTH = int(os.environ.get('LABEL_DEPTH', '16'))
RECHECK, BIGCP = 20, 1200
DO_RECHECK = os.environ.get('LABEL_RECHECK', '1') != '0'
FRESH = os.environ.get('LABEL_FRESH_GAME', '1') != '0'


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
        if FRESH:
            # 去上下文：新对局 + 清哈希，等 readyok 同步后再摆局面，
            # 保证本次搜索不带同进程任何前任局面的 TT 残留。
            self.send('ucinewgame')
            self.send('setoption name Clear Hash')
            self.send('isready'); self.wait('readyok')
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
                   f'best{DEPTH}': best, f'depth{DEPTH}': dreached,
                   f'type{DEPTH}': score['type'] if score else None,
                   f'value{DEPTH}': score['value'] if score else None,
                   f'cp_red{DEPTH}': to_red(score, p['side']) if score else None}
            if DO_RECHECK and score and (score['type'] == 'mate' or abs(rec[f'cp_red{DEPTH}']) >= BIGCP):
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
