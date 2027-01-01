#!/usr/bin/env python3
"""v5.15 探针 ③④：第十五轮 14 个不归点局面，比较实际着 vs 正招在
候选评估项下的相对评分（咱方视角 margin = eval(正招后) - eval(实际着后)，
margin>0 = 评估能把正招排在实际着前面）。
③马/象位置项 deepknight、④吃子回扣 caprebate 分别与基线对比。
用法: python3 probe_terms.py
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ['EVAL_NEW'] = ''
import engine_v515 as ev

BASE = os.path.dirname(os.path.abspath(__file__))
# (tag, idx, ply) 不归点（第十五轮报告表）
ROWS = [('blk2', 1, 66), ('blk2', 11, 38), ('blk2', 15, 92), ('blk2', 17, 54),
        ('blk2', 44, 56), ('blk2', 6, 64), ('blk3', 14, 52), ('blk3', 2, 58),
        ('blk3', 22, 104), ('blk3', 23, 38), ('blk3', 31, 24), ('blk3', 33, 50),
        ('red', 20, 37), ('red', 8, 57)]
CAP_ROWS = {('blk2', 11, 38), ('blk2', 44, 56), ('blk2', 6, 64), ('blk3', 14, 52)}
VARIANTS = [('baseline', frozenset()),
            ('+deepknight', frozenset({'deepknight'})),
            ('+caprebate', frozenset({'caprebate'})),
            ('+both', frozenset({'deepknight', 'caprebate'}))]


def board_after(moves):
    b, _ = ev.parse_fen(ev.START_FEN)
    for u in moves:
        f, t = ev.uci_to_move(u)
        b[t] = b[f]; b[f] = None
    return b


def main():
    games = {(g['tag'], g['idx']): g
             for g in json.load(open(os.path.join(BASE, 'review-games-v514.json')))}
    reviews = {}
    for fn in os.listdir(os.path.join(BASE, 'review-data')):
        d = json.load(open(os.path.join(BASE, 'review-data', fn)))
        reviews[(d['tag'], d['idx'])] = d
    out = []
    for tag, idx, ply in ROWS:
        g = games[(tag, idx)]
        rev = reviews[(tag, idx)]
        row = next(r for r in rev['our_moves'] if r['ply'] == ply)
        actual, best = row['move'], row['best']
        sign = 1 if g['our_color'] == 'r' else -1
        before = board_after(g['moves'][:ply - 1])
        res = {'tag': tag, 'idx': idx, 'ply': ply, 'actual': actual,
               'best': best, 'capture_row': (tag, idx, ply) in CAP_ROWS,
               'margins': {}}
        for name, newset in VARIANTS:
            ev._NEW = newset
            ba = board_after(g['moves'][:ply - 1] + [actual])
            bb = board_after(g['moves'][:ply - 1] + [best])
            res['margins'][name] = sign * (ev.evaluate(bb) - ev.evaluate(ba))
        out.append(res)
        print(tag, idx, 'ply', ply, actual, '->best', best,
              {k: v for k, v in res['margins'].items()}, flush=True)
    for name, _ in VARIANTS:
        ms = [r['margins'][name] for r in out]
        ok = sum(1 for m in ms if m > 0)
        print(f'{name}: 正招排前 {ok}/{len(ms)} 平均margin {sum(ms)/len(ms):.0f}')
        cap = [r['margins'][name] for r in out if r['capture_row']]
        print(f'  吃子行: 正招排前 {sum(1 for m in cap if m > 0)}/{len(cap)} '
              f'平均margin {sum(cap)/len(cap):.0f}')
    json.dump(out, open(os.path.join(BASE, 'probe-terms-result.json'), 'w'),
              ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
