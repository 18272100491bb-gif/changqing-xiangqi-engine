#!/usr/bin/env python3
"""第三十三轮 step3.2 测量：主搜索（depth>=3、ply>0、不含 qsearch）
首着截断率与 TT 着法统计。套件/协议同 census（33 局面 depth5 全窗）。
先对账：instr33 与 engine_v524 的 nodes/val/best 必须全等。
用法: python3 order_measure33.py
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('EVAL_NEW', '')
os.environ.setdefault('EVAL_ABLATE', '')
import census as cen
import importlib
base = importlib.import_module(os.environ.get('BASE_MOD', 'engine_v524'))
import instr33_engine as instr

BASE = os.path.dirname(os.path.abspath(__file__))


def main():
    rows_b, _, _ = cen.run_suite(base, base)
    # run_suite 会给 eng.cen 赋值 dict（普查口径），instr 的 cen 键不同，
    # 故手动跑一遍 instr 统计
    tot = {'ms_nodes': 0, 'tt_present': 0, 'ms_cut': 0, 'ms_cut_first': 0,
           'ms_cut_tt': 0, 'ms_cut_cap': 0}
    rows_i = []
    for c in cen.suite():
        eng = instr.Engine(depth=cen.DEPTH, time_limit=9999.0,
                           use_book=False, tt_mode='flat', mate_scan=False)
        board = c['board']
        h = instr.zobrist(board, c['side'])
        br = sum(1 for p in board if p is not None and p in 'RNC')
        bb = sum(1 for p in board if p is not None and p in 'rnc')
        val = eng.search(board[:], c['side'], cen.DEPTH, -instr.INF,
                         instr.INF, 0, h, br, bb)
        ent = eng._tt_probe(h)
        rows_i.append({'tag': c['tag'], 'nodes': eng.nodes, 'val': val,
                       'best': instr.move_to_uci(ent[3]) if ent else None})
        for k in tot:
            tot[k] += eng.cen[k]
    same = all(a['nodes'] == b['nodes'] and a['val'] == b['val']
               and a['best'] == b['best'] for a, b in zip(rows_b, rows_i))
    print('determinism vs', base.__name__, ':', 'PASS' if same else 'FAIL')
    if not same:
        for a, b in zip(rows_b, rows_i):
            if (a['nodes'], a['val'], a['best']) != (b['nodes'], b['val'], b['best']):
                print(' DIFF', a['tag'], (a['nodes'], a['val'], a['best']),
                      (b['nodes'], b['val'], b['best']))
        sys.exit(1)
    n = tot['ms_nodes']; cut = tot['ms_cut']
    print(f"main-search depth>=3 nodes: {n}")
    print(f"cutoff nodes: {cut} ({cut / n:.1%} of nodes)")
    print(f"first-move cutoff rate (of cut nodes): "
          f"{tot['ms_cut_first'] / cut:.4f}  ({tot['ms_cut_first']}/{cut})")
    print(f"TT move present rate: {tot['tt_present'] / n:.4f} "
          f"({tot['tt_present']}/{n})")
    print(f"cut by TT move: {tot['ms_cut_tt'] / cut:.4f} of cuts")
    print(f"cut by capture: {tot['ms_cut_cap'] / cut:.4f} of cuts")
    out = {'tot': tot,
           'first_move_cutoff_rate': round(tot['ms_cut_first'] / cut, 4),
           'tt_present_rate': round(tot['tt_present'] / n, 4),
           'tt_cut_share': round(tot['ms_cut_tt'] / cut, 4),
           'cap_cut_share': round(tot['ms_cut_cap'] / cut, 4)}
    fn = os.path.join(BASE, 'order-measure33-result.json')
    json.dump(out, open(fn, 'w'), ensure_ascii=False)
    print('written', fn)


if __name__ == '__main__':
    main()
