#!/usr/bin/env python3
"""第三十七轮线 3 普查计数：三开关在 census 33 局面上的节点账。

协议：depth 5 与 depth 6、mate_scan 开、关时钟、关开局库（与普查
存档口径一致，基线 depth5 总节点应为 1,984,545）。逐臂报告总节点、
相对基线变化、开关计数器（qsfix 触发数 / lazyeval 跳过率与
|full−cheap| 分桶）。输出 census37-result.json。
"""
import json, os, sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.environ.setdefault('EVAL_NEW', '')
os.environ.setdefault('EVAL_ABLATE', '')
import cengine as ce
import census as cen

ARMS = {
    'base': {},
    'qsfix': {'qsfix': True},
    'lazyeval': {'lazyeval': True},
    'tmfix': {'tmfix': True},
}


def run(depth, kw):
    tot = 0
    qs = ls = lt = 0
    hist = [0] * 6
    for c in cen.suite():
        e = ce.Engine(depth=depth, time_limit=None, use_book=False,
                      tt_mode='flat', mate_scan=True, **kw)
        e.best_move(list(c['board']), c['side'])
        st = e.last_stats
        tot += st['nodes']
        qs += st.get('qsfix_triggers', 0)
        ls += st.get('lazy_skips', 0)
        lt += st.get('lazy_total', 0)
        for i in range(6):
            hist[i] += st.get('lazy_hist', [0] * 6)[i]
    return {'nodes': tot, 'qsfix_triggers': qs, 'lazy_skips': ls,
            'lazy_total': lt, 'lazy_hist': hist}


def main():
    out = {}
    for name, kw in ARMS.items():
        out[name] = {f'depth{d}': run(d, kw) for d in (5, 6)}
        for d in (5, 6):
            r = out[name][f'depth{d}']
            print(f"{name} depth{d}: nodes={r['nodes']} "
                  f"qs_trig={r['qsfix_triggers']} "
                  f"lazy={r['lazy_skips']}/{r['lazy_total']}")
    base5 = out['base']['depth5']['nodes']
    for name in ARMS:
        n5 = out[name]['depth5']['nodes']
        out[name]['depth5_node_delta_pct'] = round(
            (n5 - base5) / base5 * 100, 2)
    with open(os.path.join(BASE, 'census37-result.json'), 'w') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
