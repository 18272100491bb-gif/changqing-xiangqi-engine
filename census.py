#!/usr/bin/env python3
"""第三十二轮地基（效率评审追加）：确定性基准套件 + 节点普查（node census）。
套件 33 局面：探针 28 例无回头点 + 起局 + 校准集抽样 4 例（开/中/残）。
协议：固定 depth=5、每局面新 Engine（TT 空）、全窗直接调 search()，
记录 nodes/time/val/best。纯速度改动的验证标准 = nodes 与选着全等（分钟级）。
普查项：qsearch 节点占比、被将节点占比、fail-high 首着截断率（健康线
85-90%）、伪合法被判非法占比（_legal_filter 口径）、TT 截断率。
组件成本（桩消融，不用 cProfile）：evaluate→仅子力 / movegen→缓存列表 /
两者同时，比较 NPS 变化估成本占比。
确定性对账：census_engine（仅计数器）与原版 engine_v516r 在同协议下
nodes/val/best 必须全等，对账不过则普查作废。
用法: python3 census.py （环境 CENSUS_VARIANTS=0 只跑全量版+对账）
"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('EVAL_NEW', '')
os.environ.setdefault('EVAL_ABLATE', '')
import engine_v516r as orig
import census_engine as ce
from probe_v522 import prefix_states, load_cases

BASE = os.path.dirname(os.path.abspath(__file__))
DEPTH = 5
CEN_KEYS = ('search', 'qsearch', 'checked', 'q_checked', 'tt_probe',
            'tt_cut', 'fh', 'fh1')


def suite():
    cases = []
    for c in load_cases():
        states = prefix_states(orig, c['prefix'])
        board, side, _ = states[-1]
        cases.append({'tag': c['tag'], 'board': board, 'side': side,
                      'phase': 'probe'})
    b, _ = orig.parse_fen(orig.START_FEN)
    cases.append({'tag': 'startpos', 'board': b, 'side': 'r', 'phase': 'opening'})
    pos = json.load(open(os.path.join(BASE, 'calib-positions.json')))
    picks = {'opening': None, 'middlegame': None, 'endgame': None}
    for p in pos:
        if picks.get(p['phase']) is None and p['total_big'] != 12:
            picks[p['phase']] = p
        if all(picks.values()):
            break
    extra_end = next(p for p in pos if p['phase'] == 'endgame' and p['fen'] != picks['endgame']['fen'])
    for name, p in list(picks.items()) + [('endgame2', extra_end)]:
        bb, sd = orig.parse_fen(p['fen'])
        cases.append({'tag': f'calib-{name}', 'board': bb, 'side': sd, 'phase': p['phase']})
    return cases


def run_suite(mod, eng_mod=None):
    eng_mod = eng_mod or mod
    rows = []
    tot_cen = {k: 0 for k in CEN_KEYS}
    tot_mg = {'cand': 0, 'out': 0}
    for c in suite():
        eng = eng_mod.Engine(depth=DEPTH, time_limit=9999.0, use_book=False,
                             tt_mode='flat', mate_scan=False)
        eng.cen = {k: 0 for k in CEN_KEYS}
        mgmod = getattr(mod, 'CEN_MOVEGEN', None)
        if mgmod is not None:
            mgmod['cand'] = 0
            mgmod['out'] = 0
        board = c['board']
        h = mod.zobrist(board, c['side'])
        br = sum(1 for p in board if p is not None and p in 'RNC')
        bb = sum(1 for p in board if p is not None and p in 'rnc')
        t0 = time.time()
        val = eng.search(board[:], c['side'], DEPTH, -mod.INF, mod.INF, 0, h, br, bb)
        dt = time.time() - t0
        ent = eng._tt_probe(h)
        best = mod.move_to_uci(ent[3]) if ent else None
        mgc = getattr(mod, 'CEN_MOVEGEN', {'cand': 0, 'out': 0})
        rows.append({'tag': c['tag'], 'phase': c['phase'], 'nodes': eng.nodes,
                     'seconds': round(dt, 3), 'val': val, 'best': best,
                     'cen': dict(eng.cen),
                     'mg_cand': mgc['cand'], 'mg_out': mgc['out']})
        for k in CEN_KEYS:
            tot_cen[k] += eng.cen[k]
        tot_mg['cand'] += rows[-1]['mg_cand']
        tot_mg['out'] += rows[-1]['mg_out']
    return rows, tot_cen, tot_mg


def agg(rows, cen, mg):
    nodes = sum(r['nodes'] for r in rows)
    secs = sum(r['seconds'] for r in rows)
    total = cen['search'] + cen['qsearch']
    return {'positions': len(rows), 'nodes': nodes, 'seconds': round(secs, 2),
            'nps': round(nodes / secs) if secs else 0,
            'qshare': round(cen['qsearch'] / total, 4) if total else 0,
            'checked_share': round((cen['checked'] + cen['q_checked']) / total, 4) if total else 0,
            'fh_first_rate': round(cen['fh1'] / cen['fh'], 4) if cen['fh'] else 0,
            'fh_nodes': cen['fh'],
            'tt_cut_rate': round(cen['tt_cut'] / cen['tt_probe'], 4) if cen['tt_probe'] else 0,
            'tt_probes': cen['tt_probe'],
            'pseudo_reject_rate': round(1 - mg['out'] / mg['cand'], 4) if mg['cand'] else 0}


def main():
    # ---- 对账：计数器版 vs 原版 ----
    rows_o, _, _ = run_suite(orig, orig)
    rows_c, cen, mg = run_suite(ce, ce)
    same = all(a['nodes'] == b['nodes'] and a['val'] == b['val'] and a['best'] == b['best']
               for a, b in zip(rows_o, rows_c))
    print(f'determinism check vs pristine: {"PASS" if same else "FAIL"}')
    if not same:
        for a, b in zip(rows_o, rows_c):
            if (a['nodes'], a['val'], a['best']) != (b['nodes'], b['val'], b['best']):
                print(' DIFF', a['tag'], (a['nodes'], a['val'], a['best']), (b['nodes'], b['val'], b['best']))
        sys.exit(1)
    out = {'depth': DEPTH, 'suite_size': len(rows_c), 'full': agg(rows_c, cen, mg),
           'rows': rows_c}
    print('FULL', json.dumps(out['full'], ensure_ascii=False))
    if os.environ.get('CENSUS_VARIANTS', '1') == '1':
        # ---- 桩消融 1：evaluate 仅子力 ----
        real_eval = ce.evaluate
        def matonly(board):
            return sum(ce.VALP[p] * (1 if p in 'RNBAKCP' else -1)
                       for p in board if p is not None)
        ce.evaluate = matonly
        rows_m, cen_m, mg_m = run_suite(ce, ce)
        ce.evaluate = real_eval
        out['matonly'] = agg(rows_m, cen_m, mg_m)
        print('MATONLY', json.dumps(out['matonly'], ensure_ascii=False))
        # ---- 桩消融 2：movegen 缓存 ----
        cache = {}
        real_lm, real_lc = ce.legal_moves, ce.legal_captures
        def key(board, color, checked, caponly):
            return (''.join(p or '.' for p in board), color, checked, caponly)
        def lm(board, color, checked=None):
            k = key(board, color, checked, False)
            if k not in cache:
                cache[k] = real_lm(board, color, checked)
            return cache[k]
        def lc(board, color, checked=None):
            k = key(board, color, checked, True)
            if k not in cache:
                cache[k] = real_lc(board, color, checked)
            return cache[k]
        ce.legal_moves, ce.legal_captures = lm, lc
        rows_g, cen_g, mg_g = run_suite(ce, ce)
        ce.legal_moves, ce.legal_captures = real_lm, real_lc
        out['movegen_cached'] = agg(rows_g, cen_g, mg_g)
        same_g = all(a['nodes'] == b['nodes'] and a['best'] == b['best']
                     for a, b in zip(rows_c, rows_g))
        out['movegen_cached_identical'] = same_g
        print('MOVEGEN_CACHED', json.dumps(out['movegen_cached'], ensure_ascii=False),
              'identical:', same_g)
    tmp = os.path.join(BASE, 'census-result.json') + '.tmp'
    json.dump(out, open(tmp, 'w'), ensure_ascii=False)
    os.replace(tmp, os.path.join(BASE, 'census-result.json'))
    print('written census-result.json')


if __name__ == '__main__':
    main()
