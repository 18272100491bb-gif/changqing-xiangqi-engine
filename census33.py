#!/usr/bin/env python3
"""第三十三轮普查/等价验证：套件同 census.py（33 局面、固定 depth5、
新 Engine 清 TT、全窗直调 search）。
1) 等价：BASE_MOD 与 TEST_MOD 逐局面 nodes/val/best 必须全等（纯速度步门）。
2) 伪合法非法率按将军/非将军节点拆分：BASE 用 _legal_filter 包装计数
   （分母=全部候选），TEST 用 _legal_one 包装计数（分母=实际被验的
   候选，惰性口径，两者分母不同、报告里分开标注）。
env: BASE_MOD（默认 engine_v523）、TEST_MOD（默认 engine_v524）。
用法: python3 census33.py
"""
import importlib, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('EVAL_NEW', '')
os.environ.setdefault('EVAL_ABLATE', '')
import census as cen

BASE = os.path.dirname(os.path.abspath(__file__))
BM = importlib.import_module(os.environ.get('BASE_MOD', 'engine_v523'))
TM = importlib.import_module(os.environ.get('TEST_MOD', 'engine_v524'))


def split_base(mod):
    counts = {True: [0, 0], False: [0, 0]}  # checked -> [cand, legal]
    orig = mod._legal_filter

    def wrap(board, color, cand, checked=None):
        eff = checked
        if eff is None:
            eff = mod.in_check(board, color)
        res = orig(board, color, cand, checked)
        counts[bool(eff)][0] += len(cand)
        counts[bool(eff)][1] += len(res)
        return res

    mod._legal_filter = wrap
    try:
        rows, _, _ = cen.run_suite(mod, mod)
    finally:
        mod._legal_filter = orig
    return rows, counts


def split_test(mod):
    counts = {True: [0, 0], False: [0, 0]}  # checked -> [tested, legal]
    orig = mod._legal_one

    def wrap(board, color, frm, to, checked, kp):
        ok = orig(board, color, frm, to, checked, kp)
        counts[bool(checked)][0] += 1
        counts[bool(checked)][1] += 1 if ok else 0
        return ok

    mod._legal_one = wrap
    try:
        rows, _, _ = cen.run_suite(mod, mod)
    finally:
        mod._legal_one = orig
    return rows, counts


def fmt_split(counts, denom_label):
    out = {}
    for k in (False, True):
        cand, legal = counts[k]
        out['checked' if k else 'not_checked'] = {
            denom_label: cand, 'legal': legal,
            'reject_rate': round(1 - legal / cand, 4) if cand else None}
    return out


def main():
    rows_b, split_b = split_base(BM)
    rows_t, split_t = split_test(TM)
    same = all(a['nodes'] == b['nodes'] and a['val'] == b['val']
               and a['best'] == b['best']
               for a, b in zip(rows_b, rows_t))
    print(f'EQUIVALENCE {BM.__name__} vs {TM.__name__}: '
          f'{"PASS" if same else "FAIL"}')
    if not same:
        for a, b in zip(rows_b, rows_t):
            if (a['nodes'], a['val'], a['best']) != (b['nodes'], b['val'], b['best']):
                print(' DIFF', a['tag'], (a['nodes'], a['val'], a['best']),
                      (b['nodes'], b['val'], b['best']))
    nb = sum(r['nodes'] for r in rows_b); sb = sum(r['seconds'] for r in rows_b)
    nt = sum(r['nodes'] for r in rows_t); st = sum(r['seconds'] for r in rows_t)
    print(f'BASE nodes={nb} time={sb:.2f}s nps={nb / sb:.0f}')
    print(f'TEST nodes={nt} time={st:.2f}s nps={nt / st:.0f} '
          f'speedup={sb / st:.3f}x')
    print('BASE illegal split (denominator=all candidates):',
          json.dumps(fmt_split(split_b, 'cand'), ensure_ascii=False))
    print('TEST illegal split (denominator=tested only, lazy):',
          json.dumps(fmt_split(split_t, 'tested'), ensure_ascii=False))
    out = {'base': BM.__name__, 'test': TM.__name__, 'equivalent': same,
           'base_nps': round(nb / sb), 'test_nps': round(nt / st),
           'speedup': round(sb / st, 3),
           'base_split': fmt_split(split_b, 'cand'),
           'test_split': fmt_split(split_t, 'tested'),
           'rows_base': rows_b, 'rows_test': rows_t}
    fn = os.path.join(BASE, 'census33-result.json')
    tmp = fn + '.tmp'
    json.dump(out, open(tmp, 'w'), ensure_ascii=False)
    os.replace(tmp, fn)
    print('written census33-result.json')
    if not same:
        sys.exit(1)


if __name__ == '__main__':
    main()
