#!/usr/bin/env python3
"""根层/评估/深度判别口径（纯函数，不碰引擎）。

输入是一次组合版回放（replay_root.replay_position 的输出）+ 冷启动
全窗探针（同深度、深两层各搜实走和皮卡鱼正招）+ 皮卡鱼正招。
分数全是我方尺（约 2.8 分 = 1cp，见 score-scale-r41.md），阈值也
按我方尺写。

为什么光看回放表分不了类：根层 alpha-beta 给非 PV 着法多半只留
界值，界值长得跟真分一模一样，半截迭代更是只搜了前面几手。所以
判别的核心证据是探针——同深度冷启动全窗把两手都真算一遍，看我方
搜索自己到底偏爱谁；回放表负责指出机制（半截截断/界值/威胁否决/
重复罚分/前八名截断），机制在场不等于机制是这手棋的病因，这条
分开记（flags 里留痕，primary 只认因果证据）。

三类加灰区：
(a) root  我方搜索同深度的真分其实不偏爱实走（正招赢实走超过
    同分带宽 13 分），是根层没把这手算到/没选上。细分看 flags：
    selection（选着层扔掉 PV）、salvaged_truncation（半截迭代
    没搜到正招）、bound_window（正招只拿到界值）、seen_penalty
    （重复罚分 515 翻的盘）、top8、threat_veto。
(b) eval  同深度真算也偏爱实走，加深两层还偏爱、差距没塌。
    评估是真觉得实走好，再给节点也白搭（至少这个深度尺度上）。
(c) depth 同深度偏爱实走，加深两层翻盘或差距塌掉大半。正招的
    好处在地平线外。
grey_near_tie 同深度两手在我方眼里基本同分（±13）。皮卡鱼眼里
    差很多、我方眼里没差——这更像评估看不见，根层修法也未必
    能把这手翻过来（同分带里谁赢看威胁和顺序），不硬塞进三类。

book / replay_mismatch / needs_probes 单列，不进分母凑数。
"""

BAND = 13      # 引擎自己的同分带宽（csearch.c 里写死的 13）
CLEAR = 80     # 我方尺 80 分 ≈ 29cp：差距到这量级算「实在」


def _rs_map(rows):
    return {r['move']: r for r in rows or []}


def structural_flags(base, pika_best, played):
    """回放表上看得见的机制痕迹。只陈述在场，不下因果结论。"""
    f = []
    a = base.get('audit') or {}
    rs = _rs_map(a.get('rs'))
    cands = {c['move']: c for c in a.get('cands') or []}
    pv = a.get('pv') or base.get('pv')
    pick = base.get('move')
    if base.get('book'):
        return ['book'], {'pv': pv}
    if base.get('salvaged'):
        f.append('salvaged')
        if a.get('rs') is not None and len(a['rs']) < a.get('n_legal', 0):
            f.append('salvaged_partial')
    if pick and pv and pick != pv:
        f.append('pick_ne_pv')
    pvc = cands.get(pv)
    if pvc and pvc.get('threat') == 2 and not pvc.get('pool'):
        f.append('pv_threat2_vetoed')
    if a.get('attempted') and a.get('aborted'):
        f.append('recheck_aborted')
    if a.get('first_ok'):
        f.append('recheck_first_ok')
    if a.get('deep_applied'):
        f.append('deep_applied')
    if a.get('source') == 4:
        f.append('no_eligible_returned_pv')
    # 上一整层的最佳跟采纳 PV 不一样：半截迭代改了主意（或没搜全）
    comp = a.get('complete') or []
    if comp:
        cb = max(comp, key=lambda r: r['score'])['move']
        if cb != pv:
            f.append('prev_complete_best_differs')
    else:
        cb = None
    ev = {'pv': pv, 'pv_score': a.get('pv_score'),
          'pick_score': base.get('score'),
          'n_legal': a.get('n_legal'), 'rs_n': len(a.get('rs') or []),
          'rs_depth': a.get('rs_depth'),
          'complete_depth': a.get('complete_depth'),
          'complete_best': cb,
          'eligible_n': a.get('ne'), 'band_n': a.get('nb'),
          'group_n': a.get('ng'), 'source': a.get('source')}
    for label, mv in (('pika', pika_best), ('played', played), ('pv', pv)):
        if not mv:
            continue
        r, c = rs.get(mv), cands.get(mv)
        ev[label] = {'in_rs': r is not None,
                     'rs': r, 'cand': c}
        if label != 'pika':
            if r and r.get('penalty'):
                f.append(f'{label}_seen_penalized')
            continue
        if r is None:
            f.append('pika_not_in_rs')
            # 没进采纳表，看看它在上一整层里排哪
            cr = _rs_map(comp).get(mv)
            ev['pika']['complete_rs'] = cr
            if cr is not None:
                f.append('pika_was_in_complete')
        elif not r.get('exact'):
            f.append('pika_bound')
        else:
            f.append('pika_exact')
        if r and r.get('penalty'):
            f.append('pika_seen_penalized')
        if r is not None and c is None:
            f.append('pika_outside_top8')
        if c is not None and c.get('threat') == 2 and not c.get('pool'):
            f.append('pika_threat2_vetoed')
    return f, ev


def _probe(probes, depth_key, mv):
    d = (probes or {}).get(depth_key) or {}
    p = d.get(mv)
    if not p or p.get('aborted') or p.get('value') is None:
        return None
    return p


def classify(base, probes=None, pika_best=None, played=None,
             extra_budgets=None, pika_scores=None):
    """判一个局面。

    base: replay_position 输出；probes: {'same': {move: probe},
    'deep': {move: probe}}，probe 含 value/pre_penalty/penalty/
    depth/nodes/aborted；extra_budgets: {倍数: replay 输出}（可选，
    2-4 倍节点整手重放，当深度类的旁证）；pika_scores: 可选
    {move: cp}（皮卡鱼眼里各手的分，有 PV 的分时能把 selection
    类坐实到客观亏分）。
    """
    played = played or base.get('played')
    flags, ev = structural_flags(base, pika_best, played)
    out = {'primary': None, 'subcase': None, 'confidence': None,
           'flags': flags, 'evidence': ev, 'needs': []}
    if played and base.get('move') != played:
        out.update(primary='replay_mismatch', confidence='high')
        ev['replay_move'] = base.get('move')
        ev['played'] = played
        return out
    if base.get('book'):
        out.update(primary='book', subcase='opening_book',
                   confidence='high')
        return out
    if pika_best and played == pika_best:
        out.update(primary='no_blunder', confidence='high')
        return out
    if not pika_best:
        out.update(primary='needs_pika_best')
        out['needs'].append('pika_best')
        return out

    pv, pick = ev.get('pv'), base.get('move')
    # (a1) 选着层当场扔掉自家 PV：PV 就是正招，或 PV 的真分比实走
    # 高出带宽（威胁 2 否决没有亏分上限，这正是它能闯的祸），或
    # 皮卡鱼说 PV 比实走好得多。带宽内的威胁挑着不算——13 分的
    # 偏好解释不了大亏分，继续走探针，痕迹留在 flags。
    if 'pick_ne_pv' in flags:
        pv_sc, pk_sc = ev.get('pv_score'), ev.get('pick_score')
        pika_pv_better = (
            pika_scores and pv in pika_scores and played in pika_scores
            and pika_scores[pv] - pika_scores[played] >= 50)
        if pv == pika_best or pika_pv_better or (
                pv_sc is not None and pk_sc is not None
                and pv_sc - pk_sc > BAND):
            sub = ('threat2_veto' if 'pv_threat2_vetoed' in flags
                   else 'selection')
            out.update(primary='root', subcase=sub, confidence='high')
            ev['pv_minus_pick'] = (pv_sc - pk_sc
                                   if pv_sc is not None and pk_sc is not None
                                   else None)
            if pv != pika_best and not pika_pv_better:
                out['needs'].append('pika_score_of_pv')
            return out
        flags.append('pick_ne_pv_within_band')

    s_played = _probe(probes, 'same', played)
    s_pika = _probe(probes, 'same', pika_best)
    if not s_played or not s_pika:
        out.update(primary='needs_probes')
        out['needs'].append('same_depth_probes')
        # 结构上最像谁，先给个提示，不算结论
        out['subcase'] = ('suspect_truncation'
                          if 'pika_not_in_rs' in flags else
                          'suspect_bound' if 'pika_bound' in flags
                          else None)
        return out

    gap0 = s_played['value'] - s_pika['value']          # >0 我方偏爱实走
    raw0 = s_played['pre_penalty'] - s_pika['pre_penalty']
    ev.update(probe_depth=s_played.get('depth'), gap_same=gap0,
              gap_same_raw=raw0,
              probe_played=s_played, probe_pika=s_pika)
    if extra_budgets:
        ev['extra_budget_picks'] = {
            str(k): v.get('move') for k, v in extra_budgets.items()}

    # (a2) 重复罚分翻的盘：罚前正招不输，罚后输了
    if raw0 <= BAND and gap0 > BAND and (s_pika.get('penalty')
                                         or s_played.get('penalty')):
        out.update(primary='root', subcase='seen_penalty',
                   confidence='high')
        return out

    # (a3) 同深度真分正招赢实走超过带宽：搜索自己会选正招，根层
    # 没让它选上。细分按正招死在哪一关。
    if gap0 < -BAND:
        if 'pika_not_in_rs' in flags:
            sub = ('salvaged_truncation' if 'salvaged_partial' in flags
                   else 'not_searched')
        elif 'pika_threat2_vetoed' in flags:
            sub = 'threat2_veto'
        elif 'pika_bound' in flags:
            # 界值按 alpha-beta 的道理本该保证真分不高于 alpha，冷
            # 启动全窗却翻了，说明 TT/LMR/窗口让「真分」本身随搜索
            # 状态漂。这一类多起来，病不在选着在搜索一致性，单记。
            sub = 'bound_window_drift'
        elif 'pika_outside_top8' in flags:
            sub = 'top8_truncation'
        elif 'pika_seen_penalized' in flags:
            sub = 'seen_penalty'
        else:
            sub = 'selection_other'
        out.update(primary='root', subcase=sub,
                   confidence='high' if gap0 < -CLEAR else 'medium')
        return out

    if gap0 <= BAND:
        out.update(primary='grey_near_tie',
                   subcase=('truncated_but_tied'
                            if 'pika_not_in_rs' in flags else 'tied'),
                   confidence='medium')
        d_played = _probe(probes, 'deep', played)
        d_pika = _probe(probes, 'deep', pika_best)
        if d_played and d_pika:
            ev['gap_deep'] = d_played['value'] - d_pika['value']
            if ev['gap_deep'] < -CLEAR:
                out['subcase'] = 'tied_now_depth_reveals'
        return out

    # 同深度真偏爱实走：加深两层分评估和深度
    d_played = _probe(probes, 'deep', played)
    d_pika = _probe(probes, 'deep', pika_best)
    if not d_played or not d_pika:
        # 没深探针时 2-4 倍节点重放能凑合当旁证，但不许当定论
        picks = ev.get('extra_budget_picks') or {}
        if picks and pika_best in picks.values():
            out.update(primary='depth', subcase='extra_budget_flip',
                       confidence='low')
        else:
            out.update(primary='eval_or_depth', confidence='low')
            out['needs'].append('deep_probes')
        return out
    gap1 = d_played['value'] - d_pika['value']
    ev.update(gap_deep=gap1, deep_depth=d_played.get('depth'),
              probe_played_deep=d_played, probe_pika_deep=d_pika)
    if gap1 <= BAND:
        out.update(primary='depth',
                   subcase='flip' if gap1 < -BAND else 'gap_gone',
                   confidence='high' if gap1 < -BAND else 'medium')
    elif gap1 <= CLEAR and gap1 < gap0 * 0.35:
        out.update(primary='depth', subcase='gap_collapsing',
                   confidence='medium')
    else:
        out.update(primary='eval',
                   subcase=('stable_clear' if gap1 > CLEAR
                            else 'stable_small'),
                   confidence='high' if gap1 > CLEAR else 'medium')
        if 'pika_not_in_rs' in flags:
            flags.append('truncation_present_not_causal')
    return out
