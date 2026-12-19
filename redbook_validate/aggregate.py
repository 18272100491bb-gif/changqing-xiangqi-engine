#!/usr/bin/env python3
"""汇总红库验证：线级 + 合并的胜和负、配对差（bootstrap 95%）、分叉率换算、审计。

读法写死在输出里：线级 100 对只够读方向，区间跨 0 就是没量出来，
不许读成没效应；全场效应估计 = 分叉率 × 配对差（没分叉的轨迹库
没改变任何一手），这个数才是跟整局天梯可比的量级。
用法：aggregate.py --positions positions.json out-*/pair-*.json
"""
import argparse, collections, glob, json, random, statistics, sys
AP = argparse.ArgumentParser(); AP.add_argument('--positions'); AP.add_argument('files', nargs='+')
A = AP.parse_args()
pairs, seen = [], set()
for f in A.files:
    for g in (glob.glob(f) or [f]):
        d = json.load(open(g))
        if d['pos_id'] in seen: print('重复对丢弃', d['pos_id'], g); continue
        seen.add(d['pos_id']); pairs.append(d)
stats = json.load(open(A.positions)).get('stats', {}) if A.positions else {}
rng = random.Random(20261219)

def boot(xs, n=10000):
    if not xs: return None
    ms = sorted(statistics.mean(rng.choices(xs, k=len(xs))) for _ in range(n))
    return [round(ms[int(.025*n)], 4), round(ms[int(.975*n)], 4)]

def row(name, ps, div=None):
    if not ps: return
    d = [p['paired_diff'] for p in ps]
    f = lambda a: f"{sum(p['games'][a]['our_score']==1 for p in ps)}W/" \
                  f"{sum(p['games'][a]['our_score']==.5 for p in ps)}D/" \
                  f"{sum(p['games'][a]['our_score']==0 for p in ps)}L " \
                  f"{statistics.mean(p['games'][a]['our_score'] for p in ps):.1%}"
    ci = boot(d); m = statistics.mean(d)
    print(f"{name}: {len(ps)}对 库 {f('book')} | 搜索 {f('search')} | "
          f"配对差 {m*100:+.1f}分 95%CI [{ci[0]*100:+.1f},{ci[1]*100:+.1f}] "
          f"SE {statistics.stdev(d)/len(d)**.5*100:.1f}" if len(d) > 1 else name)
    print(f"   书着/局 {statistics.mean(p['games']['book']['book_moves'] for p in ps):.2f} "
          f"起点半步中位 {statistics.median(p['start_ply'] for p in ps)} "
          f"差分布 {dict(sorted(collections.Counter(d).items()))} "
          f"结束 {dict(collections.Counter(p['games']['book']['reason'] for p in ps))}")
    if div is not None:
        print(f"   分叉率 {div:.1%} -> 全场效应估计 {m*div*100:+.1f}分 "
              f"[{ci[0]*div*100:+.1f},{ci[1]*div*100:+.1f}]（跟整局可比的量级）")
    return m

for line in sorted({p['line'] for p in pairs}):
    row(f"{line} {pairs[[p['line'] for p in pairs].index(line)].get('line_name','')}",
        [p for p in pairs if p['line'] == line], (stats.get(line) or {}).get('divergence_rate'))
row('合并四线', pairs)
bad = [p['pos_id'] for p in pairs if not all(v for v in p['checks'].values() if v is not None)]
nr = [p['games'][a]['nodes_total']/(p['games'][a]['search_moves']*(p.get('attest',{}).get('nodes') or 2016597))
      for p in pairs for a in ('book','search') if p['games'][a]['search_moves']]
print(f"\n审计：{len(pairs)}对，checks 失败 {bad or '无'}；单局节点比均值 {statistics.mean(nr):.4f} "
      f"最大 {max(nr):.4f}（>1.02 的局数 {sum(x>1.02 for x in nr)}，短局借额已知问题，报出来别藏）")
print('读法：线级区间跨 0 = 没量出来，不是没效应；合并读总方向，线级读哪条线该留该砍，'
      '最终坐标等天梯。')
