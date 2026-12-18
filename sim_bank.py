"""离线重放 csearch.c 银行模式（rc_mode=2）与变体。

轨迹来自一次大帽（无预留）搜索：搜索确定性，帽只决定在哪中止，
TT/历史表路径在中止前逐位相同。重放照抄 cs_root 的帽语义：
每层开跑帽压到 cap-reserve，PV 搜完放回 cap（或触发延长时抬到
ext_cap），层首已过 cap-reserve 就不再开层；中止点落到 2048 检查点，
一手根着法算搜完当且仅当它完成时的节点数 <= 当时帽+2048 量级——
这里用 policy.py 上轮的 +2048 口径，冒烟时拿实跑对拍。
选着照抄 cs_root_select 在复核中止（g_max_nodes=g_nodes）时的路径。
"""
B = 6049792

def clamp(v): return max(-4000, min(4000, v))

def uci(m):
    f, t = m // 90, m % 90
    return 'abcdefghi'[f % 9] + str(9 - f // 9) + 'abcdefghi'[t % 9] + str(9 - t // 9)

def pick(table, threats, pv_move, pv_score):
    cands = sorted(table, key=lambda x: -x[1])[:8]
    info = [(m, v, e, threats.get(m, 0), i) for i, (m, v, e) in enumerate(cands)]
    pool = [c for c in info if c[3] < 2] or info
    elig = [c for c in pool if c[2]]
    if not elig: return pv_move, pv_score
    top = max(c[1] for c in elig)
    band = [c for c in elig if c[1] >= top - 13]
    p = min(band, key=lambda c: (c[3], -c[1], c[4]))
    return p[0], p[1]

def simulate(trace, cap, ext_cap=0, drop_th=150, reserve_frac=0.18,
             min_start_frac=1/12, prev_min=-700, stop_after_ext=0.65,
             ext_persist=False, bank_mode=True):
    """cap/ext_cap 绝对节点。bank_mode=False = 纯固定帽（无预留软停）。
    ext_persist: 延长触发后后续层也保持 ext_cap（现行 C 代码每层把帽
    重压回 cap-reserve，延长只活一层；这个开关量修法版）。"""
    threats = {m: t for m, t in trace['legal']}
    reserve = int(cap * 180 / 1000) if bank_mode else 0
    prev = None          # (bestm, best, table, depth)
    completed = 0
    extended = False
    trig = None          # 第一次触发的细节
    nodes = 0
    for it in trace['iters']:
        start = it['start']
        if bank_mode and reserve and completed >= 2 and start >= cap - reserve:
            nodes = start; break
        iter_prev_best = prev[1] if prev else None
        cur_cap = cap - reserve if bank_mode else cap
        if ext_persist and extended:
            cur_cap = ext_cap
        moves = it['moves']
        done = []
        aborted = False
        is_ext_iter = ext_persist and extended
        for i, m in enumerate(moves):
            if m[3] > cur_cap + 2048:
                aborted = True; nodes = cur_cap; break
            done.append(m)
            if bank_mode and i == 0:
                cur_cap = ext_cap if (ext_persist and extended) else cap
                if (not extended or not ext_persist) and ext_cap > cap and completed >= 3 \
                        and start >= cap * min_start_frac and iter_prev_best is not None \
                        and iter_prev_best > prev_min \
                        and clamp(iter_prev_best) - clamp(m[1]) >= drop_th:
                    cur_cap = ext_cap; is_ext_iter = True
                    if not extended:
                        trig = dict(d=it['d'], start=start, pv_end=m[3],
                                    prev_best=iter_prev_best, pv_val=m[1],
                                    drop=clamp(iter_prev_best) - clamp(m[1]))
                    extended = True
        else:
            # 轨迹里这一层要么真搜完，要么在大帽处中止且手数不全
            if not it['done']:
                aborted = True; nodes = cur_cap
            else:
                nodes = it['end']
        if aborted:
            if done:
                table = [(m[0], m[1], m[2]) for m in done]
                best = max(table, key=lambda x: x[1])
                cur = (best[0], best[1], table, it['d'])
                return _out(cur, threats, nodes, 'partial', extended, trig)
            if prev is None:
                return {'move': None, 'nodes': nodes, 'why': 'no_prev',
                        'extended': extended, 'trig': trig}
            return _out(prev, threats, nodes, 'clean_abort', extended, trig)
        table = [(m[0], m[1], m[2]) for m in done]
        best = max(table, key=lambda x: x[1])
        prev = (best[0], best[1], table, it['d'])
        completed = it['d']
        if bank_mode and is_ext_iter and extended and stop_after_ext \
                and nodes >= cap * stop_after_ext and not ext_persist:
            return _out(prev, threats, nodes, 'ext_done', True, trig)
    return _out(prev, threats, nodes, 'trace_end', extended, trig)

def _out(cur, threats, nodes, why, extended, trig):
    m, sc = pick(cur[2], threats, cur[0], cur[1])
    return {'move': uci(m), 'score': sc, 'nodes': int(nodes), 'why': why,
            'extended': bool(extended), 'depth': cur[3], 'trig': trig}

def conditions(trace, cap=B):
    """逐层记录现行触发条件各条（不带银行门），看信号本身多常出现。
    口径：银行模式 cap 下，PV 在 cap-reserve 前搜完的层才有资格被
    代码检查；PV 没搜完的层代码根本看不到掉分。"""
    reserve = int(cap * 180 / 1000)
    prev_best = None; completed = 0; rows = []
    for it in trace['iters']:
        start = it['start']; moves = it['moves']
        pv = moves[0] if moves else None
        row = dict(d=it['d'], start=start, end=it['end'], done=it['done'],
                   completed_before=completed, prev_best=prev_best,
                   pv_end=pv[3] if pv else None, pv_val=pv[1] if pv else None,
                   pv_before_reserve_cap=bool(pv and pv[3] <= cap - reserve + 2048),
                   start_ge_cap12=start >= cap / 12,
                   prev_gt_m700=bool(prev_best is not None and prev_best > -700),
                   drop=(clamp(prev_best) - clamp(pv[1])) if (pv and prev_best is not None) else None,
                   no_start=bool(completed >= 2 and start >= cap - reserve))
        row['code_checks'] = bool(row['pv_before_reserve_cap'] and not row['no_start'])
        row['signal'] = bool(row['code_checks'] and completed >= 3 and row['start_ge_cap12']
                             and row['prev_gt_m700'] and (row['drop'] or -10**9) >= 150)
        rows.append(row)
        if row['no_start']:
            break
        if not it['done'] or (pv and pv[3] > cap - reserve + 2048):
            # 银行模式下这层会中止（干净或半截），后面的层实战不存在
            # 半截：PV 搜完了但整层在 cap 处断——轨迹里可能搜完，按节点判
            if pv and pv[3] > cap - reserve + 2048:
                break
            if it['end'] > cap + 2048:
                break
        if it['done'] and it['end'] <= cap + 2048:
            prev_best = max(m[1] for m in moves); completed = it['d']
        else:
            break
    return rows
