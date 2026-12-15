#!/usr/bin/env python3
"""v5.15 ①去泡沫二期离线校准（同第十三轮 bench 方法）。
evals 模式（Actions）：执黑100局采样局面，Pikafish depth16 评估（红视角）
逐分片落盘 bench-pos-shardK.json。
analyze 模式（本地）：合并 evals 局面 + 第十五轮14局复盘局面（已有真值），
逐项消融 v5.14 评估项组，算 Pearson/MAE/均值泡沫/校准MAE（线性拟合后）。
用法: python3 bench_v515.py evals|analyze
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('EVAL_NEW', '')
import engine_v515 as ev

BASE = os.path.dirname(os.path.abspath(__file__))


def board_after(moves):
    b, _ = ev.parse_fen(ev.START_FEN)
    for u in moves:
        f, t = ev.uci_to_move(u)
        b[t] = b[f]; b[f] = None
    return b


def evals_mode():
    from run_stage3_v514 import Pika
    games = json.load(open(os.path.join(BASE, 'games-black100.json')))
    si = int(os.environ.get('BENCH_SHARD_INDEX', '0'))
    st = int(os.environ.get('BENCH_SHARD_TOTAL', '1'))
    mine = [g for i, g in enumerate(games) if i % st == si]
    pk = Pika(multipv=1)
    out = []
    try:
        for g in mine:
            moves = g['moves']
            plies = list(range(12, len(moves), 3))[:40]
            for p in plies:
                side = 'r' if p % 2 == 0 else 'b'
                _, score, _, _ = pk.search(moves[:p], 16)
                if score is None:
                    continue
                v = score['value']
                cp = ((10000 - 10 * abs(v)) * (1 if v > 0 else -1)
                      if score['type'] == 'mate' else v)
                red = cp if side == 'r' else -cp
                out.append({'fen': ev.to_fen(board_after(moves[:p]), side),
                            'pika_red': red, 'src': 'blk100'})
            print('game done', g['tag'], g['seed'], len(out), flush=True)
    finally:
        pk.close()
    fn = os.path.join(BASE, f'bench-pos-shard{si}.json')
    json.dump(out, open(fn, 'w'), ensure_ascii=False)
    print('wrote', fn, len(out))


def stats(pairs):
    n = len(pairs)
    xs = [p[0] for p in pairs]; ys = [p[1] for p in pairs]
    mx = sum(xs) / n; my = sum(ys) / n
    cov = sum((x - mx) * (y - my) for x, y in pairs)
    vx = sum((x - mx) ** 2 for x in xs); vy = sum((y - my) ** 2 for y in ys)
    r = cov / max(1e-9, (vx * vy) ** 0.5)
    mae = sum(abs(x - y) for x, y in pairs) / n
    bias = sum(x - y for x, y in pairs) / n
    a = cov / max(1e-9, vx); b = my - a * mx
    cmae = sum(abs(a * x + b - y) for x, y in pairs) / n
    return {'n': n, 'pearson': round(r, 3), 'mae': round(mae),
            'bias': round(bias), 'cal_mae': round(cmae)}


def analyze_mode():
    positions = []  # (board, pika_red)
    for fn in sorted(os.listdir(BASE)):
        if fn.startswith('bench-pos-shard'):
            for rec in json.load(open(os.path.join(BASE, fn))):
                b, _ = ev.parse_fen(rec['fen'])
                positions.append((b, rec['pika_red']))
    n_bench = len(positions)
    games = {(g['tag'], g['idx']): g for g in
             json.load(open(os.path.join(BASE, 'review-games-v514.json')))}
    for fn in sorted(os.listdir(os.path.join(BASE, 'review-data'))):
        d = json.load(open(os.path.join(BASE, 'review-data', fn)))
        g = games[(d['tag'], d['idx'])]
        for i in range(10, len(g['moves']), 2):
            positions.append((board_after(g['moves'][:i]), d['evals_red'][i]))
    print('positions: bench', n_bench, 'total', len(positions))
    variants = [('full v5.14', frozenset()),
                ('-combo', frozenset({'combo'})),
                ('-advamp', frozenset({'advamp'})),
                ('-mob', frozenset({'mob'})),
                ('-knightbonus', frozenset({'knightbonus'})),
                ('-combo-advamp', frozenset({'combo', 'advamp'})),
                ('-mob-combo', frozenset({'mob', 'combo'})),
                ('-mob-combo-advamp', frozenset({'mob', 'combo', 'advamp'})),
                ('-hang(ctrl)', frozenset({'hang'})),
                ('-pin(ctrl)', frozenset({'pin'}))]
    results = {}
    for name, ab in variants:
        ev._AB = ab
        pairs = [(ev.evaluate(b), pika) for b, pika in positions]
        results[name] = stats(pairs)
        print(name, results[name], flush=True)
    json.dump(results, open(os.path.join(BASE, 'bench-v515-result.json'), 'w'),
              ensure_ascii=False, indent=1)


if __name__ == '__main__':
    if sys.argv[1] == 'evals':
        evals_mode()
    else:
        analyze_mode()
