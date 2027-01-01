#!/usr/bin/env python3
"""第三十四轮 C 核心骨架验证：evaluate 的 C 移植（eval_c.c + ceval.py）。

三道检验（口径与前轮普查套件一致）：
1. 评估等价：calib-positions.json 全部 7,272 局面，C 版与 Python 版
   evaluate 逐局面比对，必须全等；
2. 基准等价：普查 33 局面套件（census.suite），固定 depth=5 直接调
   search()，Python 评估 vs C 评估（monkeypatch 模块全局 evaluate），
   nodes/val/best 必须逐局面全等；
3. 速度：(a) 评估通量——calib 抽样 200 局面循环调用，Python 版 vs
   C 路径（含棋盘编码转换）calls/s 与倍数；(b) 基准端到端总耗时与 NPS。
预注册门（动手前定死）：等价任一项不过，或评估通量倍数 < 5 倍，
则骨架判定不达标、停下记账，不做全量移植。
用法: python3 bench_ceval.py
"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('EVAL_NEW', '')
os.environ.setdefault('EVAL_ABLATE', '')
import engine_v528 as e
import ceval
from census import suite

BASE = os.path.dirname(os.path.abspath(__file__))


def atomic_dump(obj, fn):
    tmp = fn + f'.tmp{os.getpid()}'
    with open(tmp, 'w') as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, fn)


def main():
    out = {}
    # ---- 1. 评估等价（7,272 校准局面） ----
    pos = json.load(open(os.path.join(BASE, 'calib-positions.json')))
    mism = []
    for p in pos:
        board, _ = e.parse_fen(p['fen'])
        a = e.evaluate(board)
        b = ceval.evaluate_c(board)
        if a != b:
            mism.append({'fen': p['fen'], 'py': a, 'c': b})
            if len(mism) >= 5:
                break
    out['eval_equality'] = {'n': len(pos), 'mismatches': len(mism),
                            'examples': mism}
    print(f'eval equality: {len(pos)} positions, mismatches={len(mism)}',
          flush=True)

    # ---- 3a. 评估通量 ----
    boards = []
    for p in pos[::36][:200]:
        board, _ = e.parse_fen(p['fen'])
        boards.append(board)
    reps = 20000
    t0 = time.time()
    for i in range(reps):
        e.evaluate(boards[i % len(boards)])
    dt_py = time.time() - t0
    t0 = time.time()
    for i in range(reps):
        ceval.evaluate_c(boards[i % len(boards)])
    dt_c = time.time() - t0
    bufs = [ceval.encode(b) for b in boards]
    t0 = time.time()
    for i in range(reps):
        ceval.evaluate_c_raw(bufs[i % len(bufs)])
    dt_raw = time.time() - t0
    out['throughput'] = {
        'reps': reps,
        'py_calls_per_s': round(reps / dt_py),
        'c_path_calls_per_s': round(reps / dt_c),
        'c_raw_calls_per_s': round(reps / dt_raw),
        'speedup_path': round(dt_py / dt_c, 2),
        'speedup_raw': round(dt_py / dt_raw, 2)}
    print(f"throughput: py={out['throughput']['py_calls_per_s']}/s "
          f"c_path={out['throughput']['c_path_calls_per_s']}/s "
          f"({out['throughput']['speedup_path']}x) "
          f"c_raw={out['throughput']['c_raw_calls_per_s']}/s "
          f"({out['throughput']['speedup_raw']}x)", flush=True)

    # ---- 2. 基准等价 + 端到端速度 ----
    cases = suite()

    def run_bench():
        rows = []
        tot_nodes = 0
        t0 = time.time()
        for c in cases:
            eng = e.Engine(depth=5, time_limit=9999.0, use_book=False,
                           tt_mode='flat', mate_scan=False)
            board = c['board']
            h = e.zobrist(board, c['side'])
            br = sum(1 for p in board if p is not None and p in 'RNC')
            bb = sum(1 for p in board if p is not None and p in 'rnc')
            val = eng.search(board[:], c['side'], 5, -e.INF, e.INF, 0,
                             h, br, bb)
            ent = eng._tt_probe(h)
            best = e.move_to_uci(ent[3]) if ent else None
            rows.append({'tag': c['tag'], 'nodes': eng.nodes,
                         'val': val, 'best': best})
            tot_nodes += eng.nodes
        return rows, tot_nodes, time.time() - t0

    rows_py, nodes_py, dt_bench_py = run_bench()
    orig_eval = e.evaluate
    e.evaluate = ceval.evaluate_c
    try:
        rows_c, nodes_c, dt_bench_c = run_bench()
    finally:
        e.evaluate = orig_eval
    diffs = [i for i, (a, b) in enumerate(zip(rows_py, rows_c)) if a != b]
    out['bench'] = {'positions': len(cases), 'diffs': len(diffs),
                    'nodes_py': nodes_py, 'nodes_c': nodes_c,
                    'seconds_py': round(dt_bench_py, 2),
                    'seconds_c': round(dt_bench_c, 2),
                    'speedup_endtoend': round(dt_bench_py / dt_bench_c, 2),
                    'diff_rows': [rows_py[i] for i in diffs[:5]]}
    print(f"bench: {len(cases)} positions, diffs={len(diffs)}, "
          f"nodes py={nodes_py} c={nodes_c}, "
          f"time py={dt_bench_py:.1f}s c={dt_bench_c:.1f}s "
          f"({out['bench']['speedup_endtoend']}x)", flush=True)
    atomic_dump(out, os.path.join(BASE, 'ceval-result.json'))
    print('wrote ceval-result.json', flush=True)


if __name__ == '__main__':
    main()
