#!/usr/bin/env python3
"""第三十五轮探针：28 例失误套件，v5.29 与 v5.16r 同轮同协议对照。

协议与第三十四轮 TM 标志分析一致（源自三十二轮基线探针）：
每例取 prefix 末状态，新建 Engine(depth=6, time_limit=6.0,
use_book=False, tt_mode='flat', mate_scan=True)，记录最终选点；
is_bad = 选点 == 该例已知坏手。基线参照：三十四轮实测 v5.16r
坏手 12/28；本脚本同轮重跑 v5.16r 作对照，以本轮数字为准。
env: PROBE_MOD=v516r|v529、PROBE_SHARD_INDEX/PROBE_SHARD_TOTAL。
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('EVAL_NEW', '')
os.environ.setdefault('EVAL_ABLATE', '')

MOD = os.environ.get('PROBE_MOD', 'v529')
mod = __import__('engine_' + MOD)
from probe_v522 import prefix_states, load_cases

BASE = os.path.dirname(os.path.abspath(__file__))


def main():
    cases = load_cases()
    si = int(os.environ.get('PROBE_SHARD_INDEX', '0'))
    st = int(os.environ.get('PROBE_SHARD_TOTAL', '1'))
    out = []
    for i, c in enumerate(cases):
        if i % st != si:
            continue
        states = prefix_states(mod, c['prefix'])
        board, side, _ = states[-1]
        eng = mod.Engine(depth=6, time_limit=6.0, use_book=False,
                         tt_mode='flat', mate_scan=True)
        mv, _ = eng.best_move(board, side)
        pick = mod.move_to_uci(mv) if mv else None
        rec = {'tag': c['tag'], 'pick': pick, 'bad': c['bad'],
               'is_bad': pick == c['bad'],
               'completed_depth': eng.last_stats.get('completed_depth'),
               'nodes': eng.last_stats.get('nodes')}
        out.append(rec)
        print(f"probe {MOD} {c['tag']}: pick={pick} bad={c['bad']} "
              f"is_bad={rec['is_bad']}", flush=True)
    fn = os.path.join(BASE, f'probe-fix-r35-{MOD}-shard{si}of{st}.json')
    with open(fn, 'w') as f:
        json.dump(out, f, ensure_ascii=False)
    bad = sum(r['is_bad'] for r in out)
    print(f'PROBE {MOD} shard{si}/{st}: {bad}/{len(out)} bad')


if __name__ == '__main__':
    main()
