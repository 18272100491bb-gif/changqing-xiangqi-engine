#!/usr/bin/env python3
"""第三十四轮：时间管理标志分析（先测量，不搭建）。

问题（Sonnet 评审）：剂量-反应显示失误局面多给深度就翻（depth7 翻 5、
depth8 再翻 5）——若能在实战中识别"这步不稳"，把简单着法省下的时间
挪给不稳着法，等于局部加深。本脚本检验候选不稳定标志能否在选点前
区分坏手与正确着法。

协议与第三十二轮基线探针完全一致：28 例（blk4 执黑 13 + s4 执红 15），
取探针局面本身（prefix 末状态），每例新建 v5.16r 仪器版实例，
Engine(depth=6, time_limit=6.0, use_book=False, tt_mode='flat',
mate_scan=True)，记录最终选点 + 全部迭代日志。
标签：is_bad = 本轮实测选点 == 该例已知坏手 bad。
（基线坏手数以三十二轮 probe_v523 同口径 12/28 为参照，本轮实测为准。）

候选标志（全部只用主搜索迭代加深日志，根复核前即可得）：
- F1 switch_last：最后一层最佳着法 != 上一层最佳着法；
- F2 switches：迭代间最佳着法总变化次数（层数≥2 起计）；
- F3 score_drop：最后一层最佳分较上一层下降 ≥50cp；
- F4 tie：最后一层根着法中 ≥3 手分数在最佳分 25cp 以内（根分含 PVS
  窗口界，作近似同分平台测度）；
- F_any：F1|F3|(F2>=2)|F4 任一触发。

预注册判读（动手前定死）：存在某标志（或 F_any）同时满足
precision ≥ 50% 且 recall ≥ 50%（以本轮实测标签计），则标志分析通过，
另行估算时间再分配期望收益、写入第三十五轮搭建方案；
否则当场判死、记账收工，本方向不再投入。
用法: python3 tm_flags.py（env TM_SHARD_INDEX/TM_SHARD_TOTAL 分片）
"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('EVAL_NEW', '')
os.environ.setdefault('EVAL_ABLATE', '')
import instr34_engine as ins
from probe_v522 import prefix_states, load_cases

BASE = os.path.dirname(os.path.abspath(__file__))


def atomic_dump(obj, fn):
    tmp = fn + f'.tmp{os.getpid()}'
    with open(tmp, 'w') as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, fn)


def flags_of(iters):
    """iters: [{'depth','best','score','root':[(uci,val),...]}, ...]"""
    f = {'F1': False, 'F2': 0, 'F3': False, 'F4': False}
    if len(iters) >= 2:
        f['F1'] = iters[-1]['best'] != iters[-2]['best']
        f['F2'] = sum(1 for a, b in zip(iters, iters[1:])
                      if a['best'] != b['best'])
        f['F3'] = iters[-1]['score'] < iters[-2]['score'] - 50
    if iters:
        root = iters[-1]['root']
        if root:
            best = max(v for _, v in root)
            f['F4'] = sum(1 for _, v in root if v >= best - 25) >= 3
    f['F_any'] = bool(f['F1'] or f['F3'] or f['F2'] >= 2 or f['F4'])
    return f


def main():
    si = int(os.environ.get('TM_SHARD_INDEX', '0'))
    st = int(os.environ.get('TM_SHARD_TOTAL', '1'))
    cases = [c for i, c in enumerate(load_cases()) if i % st == si]
    print(f'shard {si}/{st}: {len(cases)} cases', flush=True)
    rows = []
    for c in cases:
        states = prefix_states(ins, c['prefix'])
        board, side, seen = states[-1]
        assert side == c['color'], (c['tag'], side, c['color'])
        eng = ins.Engine(depth=6, time_limit=6.0, use_book=False,
                         tt_mode='flat', mate_scan=True)
        t0 = time.time()
        mv, val = eng.best_move(board[:], side, seen=set(seen))
        pick = ins.move_to_uci(mv) if mv else None
        iters = [{'depth': it['depth'], 'best': it['best'],
                  'score': it['score'],
                  'root_top': sorted(it['root'], key=lambda x: -x[1])[:6]}
                 for it in eng.iter_log]
        rec = {'tag': c['tag'], 'color': c['color'], 'bad': c['bad'],
               'best20': c['best20'], 'pick': pick,
               'is_bad': pick == c['bad'], 'val': val,
               'completed_depth': eng.last_stats.get('completed_depth'),
               'nodes': eng.nodes, 'seconds': round(time.time() - t0, 2),
               'iters': iters, 'flags': flags_of(eng.iter_log)}
        rows.append(rec)
        print(f"{rec['tag']}: pick={pick} bad={c['bad']} is_bad={rec['is_bad']} "
              f"flags={rec['flags']} {rec['seconds']}s", flush=True)
    out = {'shard': si, 'of': st, 'cases': rows}
    atomic_dump(out, os.path.join(BASE, f'tm-flags-result-shard{si}.json'))
    nb = sum(r['is_bad'] for r in rows)
    print(f'shard {si} done: bad {nb}/{len(rows)}', flush=True)


if __name__ == '__main__':
    main()
