#!/usr/bin/env python3
"""第三十八轮线 1 QS 普查：census37.py 口径，基线口径换成本轮的
tmfix 基线（CTL = 仅 tmfix；QS = tmfix + qsfix）。

协议：33 局面、depth 5 与 depth 6、mate_scan 开、关时钟、关开局库。
报总节点、相对基线变化百分比、qsfix 触发计数。
输出 census38-result.json（仓库根）。
"""
import json, os, sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.environ.setdefault('EVAL_NEW', '')
os.environ.setdefault('EVAL_ABLATE', '')
import cengine as ce
import census as cen

ARMS = {
    'ctl_tmfix': {'tmfix': True},
    'qs_tmfix': {'tmfix': True, 'qsfix': True},
}


def run(depth, kw):
    tot = 0
    qs = 0
    for c in cen.suite():
        e = ce.Engine(depth=depth, time_limit=None, use_book=False,
                      tt_mode='flat', mate_scan=True, **kw)
        e.best_move(list(c['board']), c['side'])
        st = e.last_stats
        tot += st['nodes']
        qs += st.get('qsfix_triggers', 0)
    return {'nodes': tot, 'qsfix_triggers': qs}


def main():
    out = {}
    for name, kw in ARMS.items():
        out[name] = {f'depth{d}': run(d, kw) for d in (5, 6)}
        for d in (5, 6):
            r = out[name][f'depth{d}']
            print(f"{name} depth{d}: nodes={r['nodes']} "
                  f"qs_trig={r['qsfix_triggers']}")
    base5 = out['ctl_tmfix']['depth5']['nodes']
    base6 = out['ctl_tmfix']['depth6']['nodes']
    for name in ARMS:
        out[name]['depth5_node_delta_pct'] = round(
            (out[name]['depth5']['nodes'] - base5) / base5 * 100, 2)
        out[name]['depth6_node_delta_pct'] = round(
            (out[name]['depth6']['nodes'] - base6) / base6 * 100, 2)
    with open(os.path.join(BASE, 'census38-result.json'), 'w') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print('wrote census38-result.json')


if __name__ == '__main__':
    main()
