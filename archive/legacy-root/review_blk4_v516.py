#!/usr/bin/env python3
"""第二十三轮：v5.16 执黑 lv4 13 局绝杀败局复盘 + 颜色不对称验证。

- Pikafish depth16 逐手链式复盘（大漏 depth20 复核），定位不归点（口径同
  第十九轮：单手漏损≥150、走后咱分≤-300、此后永不回 -150 以上；
  无单手满足回退 gradual）。
- 不归点探针（咱执黑，depth6/6s 对局口径，use_book=False）：
  a) v5.16 定版（CaptureEngine 捕获 _root_select 内部候选表：scout 分、
     threat、复核精确分、同分带构成、threat=2 否决名单）；
  b) 关 mate_scan 版同口径对照；
  c) 镜像探针：局面 180° 旋转+颜色互换成红方局面，v5.16 同口径重算，
     选点映回黑方坐标对照——检验选着层颜色对称性；
  d) 评估对称性：evaluate(原局面) + evaluate(镜像局面) 应为 0。
- 假设4（复核原子回退）：不归点 + 每局另取 2 个大漏手局面，用定版口径
  重算，记录 root_recheck_aborted 触发与选点是否=实战着。
逐局落盘 review-blk4-game-<idx>.json，可断点续跑。
分片 REVIEW_SHARD_INDEX/TOTAL 按局序取模。
"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from run_stage3_v514 import Pika
import engine_v516 as ev

BASE = os.path.dirname(os.path.abspath(__file__))
DEPTH, RECHECK, BIG = 16, 20, 150


# ---------------- CaptureEngine：_root_select 逐字复制 + 捕获 ----------------
class CaptureEngine(ev.Engine):
    def _root_select(self, board, color, h0, big_r, big_b, seen, completed,
                     t_start):
        cands = sorted(self._root_scores, key=lambda x: -x[0])[:8]
        info = []
        for i, (val, m) in enumerate(cands):
            piece = board[m[0]]
            cap = board[m[1]]
            board[m[1]] = piece; board[m[0]] = None
            try:
                w = self._mate_threat(board, color)
            finally:
                board[m[0]] = piece; board[m[1]] = cap
            info.append({'move': m, 'score': val, 'scout': val, 'threat': w,
                         'ord': i, 'exact': None, 'deepened': False})
        pool = [c for c in info if c['threat'] < 2] or info
        top = max(c['score'] for c in pool)
        group = [c for c in pool if c['score'] >= top - 10]
        rechecked = deepened = 0
        aborted = 0
        if len(group) > 1 and completed >= 2:
            saved_deadline = self.deadline
            self.deadline = (t_start + self.time_limit
                             if self.time_limit else None)
            ok = True
            try:
                for c in group:
                    c['exact'] = self._root_move_value(
                        board, color, c['move'], completed, h0, big_r,
                        big_b, seen)
                    rechecked += 1
                t2 = max(c['exact'] for c in group)
                tied = [c for c in group if c['exact'] >= t2 - 10]
                if 1 < len(tied) <= 4:
                    for c in tied:
                        c['exact'] = self._root_move_value(
                            board, color, c['move'], completed + 1, h0,
                            big_r, big_b, seen)
                        c['deepened'] = True
                        deepened += 1
            except TimeoutError:
                ok = False
            finally:
                self.deadline = saved_deadline
            if ok:
                for c in group:
                    if c['exact'] is not None:
                        c['score'] = c['exact']
            else:
                aborted = 1
                rechecked = deepened = 0
                for c in group:
                    c['exact'] = None
        best_score = max(c['score'] for c in pool)
        band = [c for c in pool if c['score'] >= best_score - 10]
        pick = min(band, key=lambda c: (c['threat'], -c['score'], c['ord']))
        stats = {'mate_scan_worst': pick['threat'],
                 'root_tie_group': len(group),
                 'root_rechecked': rechecked,
                 'root_deepened': deepened,
                 'root_recheck_aborted': aborted,
                 'root_band': len(band)}
        u = ev.move_to_uci
        self._cap = {
            'cands': [{'move': u(c['move']), 'scout': c['scout'],
                       'threat': c['threat'], 'exact': c['exact'],
                       'final': c['score'], 'deepened': c['deepened'],
                       'in_pool': c in pool, 'in_group': c in group,
                       'in_band': c in band} for c in info],
            'vetoed': [u(c['move']) for c in info if c['threat'] >= 2],
            'pick': u(pick['move'])}
        return pick['move'], pick['score'], stats


# ---------------- 镜像工具（180° 旋转 + 颜色互换） ----------------
def mirror_sq(i):
    x, y = i % 9, i // 9
    return (9 - y) * 9 + (8 - x)


def mirror_board(board):
    nb = [None] * 90
    for i, p in enumerate(board):
        if p is not None:
            nb[mirror_sq(i)] = p.swapcase()
    return nb


def mirror_uci(u):
    def sq(s):
        return chr(ord('a') + 8 - (ord(s[0]) - ord('a'))) + str(9 - int(s[1]))
    return sq(u[:2]) + sq(u[2:4])


def board_after(moves_prefix):
    board, _ = ev.parse_fen(ev.START_FEN)
    seen = set()
    b = board[:]
    seen.add(ev.to_fen(b, 'r'))
    for i, m in enumerate(moves_prefix):
        mv = ev.uci_to_move(m)
        b[mv[1]] = b[mv[0]]; b[mv[0]] = None
        seen.add(ev.to_fen(b, 'b' if i % 2 == 0 else 'r'))
    return b, seen


def load_games():
    games = json.load(open(os.path.join(BASE, 'review-games-blk4.json')))
    si = int(os.environ.get('REVIEW_SHARD_INDEX', '0'))
    st = int(os.environ.get('REVIEW_SHARD_TOTAL', '1'))
    return [g for i, g in enumerate(games) if i % st == si]


def to_red(score, side_to_move):
    v = score['value']
    cp = (10000 - 10 * abs(v)) * (1 if v > 0 else -1) if score['type'] == 'mate' else v
    return cp if side_to_move == 'r' else -cp


def piece_at(moves_prefix, uci):
    board, _ = ev.parse_fen(ev.START_FEN)
    for m in moves_prefix:
        mv = ev.uci_to_move(m)
        board[mv[1]] = board[mv[0]]; board[mv[0]] = None
    mv = ev.uci_to_move(uci)
    return board[mv[0]], board[mv[1]]


def term_red(side_to_move):
    return 10000 if side_to_move == 'b' else -10000


def phase_of(ply, total):
    frac = ply / max(total, 1)
    return 'opening' if frac <= 0.25 else ('middlegame' if frac <= 0.7 else 'endgame')


def run_cfg(eng, board, color, seen, bad, best):
    """对局口径跑一档，返回选点+stats+候选表（CaptureEngine 才有 cap）。"""
    t0 = time.time()
    mv, score = eng.best_move(board[:], color,
                              seen=set(seen) if seen is not None else None)
    pick = ev.move_to_uci(mv) if mv else None
    root = sorted(((v, ev.move_to_uci(m)) for v, m in eng._root_scores),
                  reverse=True)
    st = eng.last_stats
    out = {'pick': pick, 'score': score, 'picked_bad': pick == bad,
           'picked_best': pick == best,
           'seconds': round(time.time() - t0, 2),
           'completed_depth': st.get('completed_depth'),
           'nodes': eng.nodes,
           'mate_scan_worst': st.get('mate_scan_worst'),
           'root_tie_group': st.get('root_tie_group'),
           'root_rechecked': st.get('root_rechecked'),
           'root_deepened': st.get('root_deepened'),
           'root_recheck_aborted': st.get('root_recheck_aborted'),
           'root_band': st.get('root_band'),
           'root_top5': [[u, v] for v, u in root[:5]],
           'bad_root_score': dict((u, v) for v, u in root).get(bad),
           'best_root_score': dict((u, v) for v, u in root).get(best)}
    cap = getattr(eng, '_cap', None)
    if cap is not None:
        out['cap'] = cap
        by_move = {c['move']: c for c in cap['cands']}
        out['bad_cand'] = by_move.get(bad)
        out['best_cand'] = by_move.get(best)
    return out


def probe_noreturn(prefix, bad, best):
    """不归点四联探针：定版 / 关扫描 / 镜像 / 评估对称。"""
    board, seen = board_after(prefix)
    out = {}
    eng = CaptureEngine(depth=6, time_limit=6.0, use_book=False)
    out['ship'] = run_cfg(eng, board, 'b', seen, bad, best)
    eng2 = ev.Engine(depth=6, time_limit=6.0, use_book=False, mate_scan=False)
    out['noscan'] = run_cfg(eng2, board, 'b', seen, bad, best)
    # 镜像：局面旋转成红方，着法全部镜像重放建 seen
    m_prefix = [mirror_uci(m) for m in prefix]
    m_board, m_seen = board_after(m_prefix)
    assert m_board == mirror_board(board), 'mirror board mismatch'
    eng3 = CaptureEngine(depth=6, time_limit=6.0, use_book=False)
    mres = run_cfg(eng3, m_board, 'r', m_seen,
                   mirror_uci(bad), mirror_uci(best))
    mres['pick_back'] = mirror_uci(mres['pick']) if mres['pick'] else None
    mres['picked_bad_back'] = mres['pick_back'] == bad
    mres['picked_best_back'] = mres['pick_back'] == best
    if 'cap' in mres:
        for c in mres['cap']['cands']:
            c['move_back'] = mirror_uci(c['move'])
        mres['cap']['pick_back'] = mirror_uci(mres['cap']['pick'])
    out['mirror'] = mres
    out['eval_sym'] = {'eval_red': ev.evaluate(board),
                       'eval_mirror_red': ev.evaluate(m_board),
                       'sum_should_be_0': ev.evaluate(board) + ev.evaluate(m_board)}
    return out


def review_one(pk, g):
    moves = g['moves']; n = len(moves)
    evals, bests = [], []
    for i in range(n + 1):
        side = 'r' if i % 2 == 0 else 'b'
        best, score, pv, _ = pk.search(moves[:i], DEPTH)
        if score is None:
            evals.append(10000 if side == 'b' else -10000)
        else:
            evals.append(to_red(score, side))
        bests.append(best)
    our = 'b'; sign = -1
    rows = []
    for i, m in enumerate(moves):
        side = 'r' if i % 2 == 0 else 'b'
        if side != our:
            continue
        leak = sign * (evals[i] - evals[i + 1])
        lg = g['log'][i] if i < len(g['log']) else {}
        rows.append({'ply': i + 1, 'move_no': i // 2 + 1, 'move': m,
                     'piece': lg.get('piece'), 'capture': lg.get('capture'),
                     'in_check_before': lg.get('in_check_before'),
                     'our_eval_red_before': lg.get('our_eval_red_before'),
                     'eval_before_our': sign * evals[i],
                     'eval_after_our': sign * evals[i + 1],
                     'eval_red_before': evals[i], 'eval_red_after': evals[i + 1],
                     'leak': leak, 'best': bests[i], 'pv': None})
    big = sorted([r for r in rows if r['leak'] > BIG], key=lambda r: -r['leak'])[:6]
    for r in big:
        i = r['ply'] - 1
        b20, s20, pv20, _ = pk.search(moves[:i], RECHECK)
        side_next = 'r'
        _, s_act, pv_act, _ = pk.search(moves[:i + 1], RECHECK)
        e_act = term_red(side_next) if s_act is None else to_red(s_act, side_next)
        _, s_best, _, _ = pk.search(moves[:i] + [b20], RECHECK)
        e_best = term_red(side_next) if s_best is None else to_red(s_best, side_next)
        r['recheck'] = {'best20': b20, 'pv20': pv20[:6],
                        'pv_after_actual20': pv_act[:6],
                        'eval20_before_our': sign * to_red(s20, our),
                        'leak20': sign * (to_red(s20, our) - e_act),
                        'eval20_after_actual_our': sign * e_act,
                        'eval20_after_best_our': sign * e_best,
                        'gain20_best_vs_actual': sign * (e_best - e_act)}
        bp, bc = piece_at(moves[:i], b20)
        r['best_piece'] = bp; r['best_capture'] = bc

    def eff_leak(r):
        return r['recheck']['leak20'] if 'recheck' in r else r['leak']

    def never_back(idx):
        return all(rows[j]['eval_after_our'] <= -150 for j in range(idx, len(rows)))

    nr_idx, nr_kind = None, None
    for j, r in enumerate(rows):
        if eff_leak(r) >= 150 and r['eval_after_our'] <= -300 and never_back(j):
            nr_idx, nr_kind = j, 'single_blow'
            break
    if nr_idx is None:
        for j, r in enumerate(rows):
            if r['eval_after_our'] <= -300 and never_back(j):
                nr_idx, nr_kind = j, 'gradual'
                break
    noreturn = None
    extra_probes = []
    if nr_idx is not None:
        r = rows[nr_idx]
        i = r['ply'] - 1
        piece, cap = piece_at(moves[:i], r['move'])
        best20 = r['recheck']['best20'] if 'recheck' in r else r['best']
        noreturn = {'ply': r['ply'], 'move_no': r['move_no'], 'move': r['move'],
                    'piece': piece, 'capture': cap, 'kind': nr_kind,
                    'leak': r['leak'],
                    'leak20': r['recheck']['leak20'] if 'recheck' in r else None,
                    'eval_before_our': r['eval_before_our'],
                    'eval_after_our': r['eval_after_our'],
                    'best16': r['best'], 'best20': best20,
                    'eval20_before_our': r['recheck']['eval20_before_our'] if 'recheck' in r else None,
                    'eval20_after_best_our': r['recheck']['eval20_after_best_our'] if 'recheck' in r else None,
                    'eval20_after_actual_our': r['recheck']['eval20_after_actual_our'] if 'recheck' in r else None,
                    'pv_after_actual20': r['recheck']['pv_after_actual20'] if 'recheck' in r else None,
                    'in_check_before': r.get('in_check_before'),
                    'phase': phase_of(r['ply'], n)}
        # 先手结构性证据：不归点之前咱分已≤-300 的我方手数
        pre = rows[:nr_idx]
        noreturn['pre_below300_count'] = sum(1 for x in pre if x['eval_after_our'] <= -300)
        noreturn['pre_below300_maxrun'] = 0
        run = 0
        for x in pre:
            run = run + 1 if x['eval_after_our'] <= -300 else 0
            noreturn['pre_below300_maxrun'] = max(noreturn['pre_below300_maxrun'], run)
        # 分类（证据规则，聚合时再人工复核）
        eb, lb, eab = (noreturn['eval_before_our'], noreturn['leak20'],
                       noreturn['eval20_after_best_our'])
        if eab is not None and eab <= -300:
            cls = 'already_dead'
        elif nr_kind == 'gradual':
            cls = 'structural_gradual'
        elif eb <= -300:
            cls = 'structural_pressed'
        elif eb >= -200 and (lb or 0) >= 300:
            cls = 'self_collapse'
        else:
            cls = 'mixed'
        noreturn['structure_class'] = cls
        noreturn['probe'] = probe_noreturn(moves[:i], r['move'], best20)
        # 额外大漏手探针（假设4）：除不归点外 leak20/leak 最大的 2 手
        others = [x for x in big if x['ply'] != r['ply']][:2]
        for x in others:
            xi = x['ply'] - 1
            xb, xseen = board_after(moves[:xi])
            xbest = x['recheck']['best20'] if 'recheck' in x else x['best']
            eng = CaptureEngine(depth=6, time_limit=6.0, use_book=False)
            res = run_cfg(eng, xb, 'b', xseen, x['move'], xbest)
            extra_probes.append({'ply': x['ply'], 'move': x['move'],
                                 'leak': x['leak'],
                                 'leak20': x['recheck']['leak20'] if 'recheck' in x else None,
                                 'probe': res})
    return {'tag': g['tag'], 'idx': g['idx'], 'our_color': our,
            'opening': g['opening'], 'plies': n, 'result': g['result'],
            'evals_red': evals, 'our_moves': rows, 'noreturn': noreturn,
            'extra_leak_probes': extra_probes}


def main():
    games = load_games()
    pk = Pika()
    try:
        for g in games:
            out = os.path.join(BASE, f"review-blk4-game-{g['idx']}.json")
            if os.path.exists(out):
                print('skip', out, flush=True)
                continue
            t = time.time()
            rec = review_one(pk, g)
            tmp = out + '.tmp'
            json.dump(rec, open(tmp, 'w'), ensure_ascii=False)
            os.replace(tmp, out)
            nr = rec['noreturn']
            info = ''
            if nr:
                p = nr['probe']
                info = (f"nr ply={nr['ply']} {nr['move']} leak20={nr['leak20']} "
                        f"kind={nr['kind']} cls={nr['structure_class']} "
                        f"ship_bad={p['ship']['picked_bad']} "
                        f"noscan_bad={p['noscan']['picked_bad']} "
                        f"mirror_bad={p['mirror']['picked_bad_back']} "
                        f"aborted={p['ship']['root_recheck_aborted']}")
            print(f"done blk4 #{g['idx']} plies={rec['plies']} "
                  f"{time.time()-t:.0f}s {info}", flush=True)
    finally:
        pk.close()


if __name__ == '__main__':
    main()
