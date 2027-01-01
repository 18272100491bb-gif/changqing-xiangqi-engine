#!/usr/bin/env python3
"""第十九轮：阶段4 两轮 25 局败局复盘 + 深度探针合一。
- Pikafish depth16 逐手链式复盘（大漏 depth20 复核），定位不归点：
  咱方某手漏损≥150、走后咱视角分≤-300、且此后咱方每手走后分永不回 -150 以上。
  无单手满足时回退：走后分首次永久跌破 -300 的那手（标 gradual）。
- 深度探针：不归点局面用 v5.15 引擎分别 depth5/6/7（无 4s 截断，宽时限兜底）
  重算根选点，看是否翻转（不再选原坏手）；另加 depth7 关 mate_scan 一跑做对照。
逐局落盘 review-s4-<tag>-game-<idx>.json，可断点续跑。分片 REVIEW_SHARD_INDEX/TOTAL。
"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from run_stage3_v514 import Pika
import engine_v515 as ev

BASE = os.path.dirname(os.path.abspath(__file__))
DEPTH, RECHECK, BIG = 16, 20, 150
PROBE_TL = {5: 180, 6: 420, 7: 900}  # 兜底时限（秒），正常不触发，只防爆

def load_games():
    games = json.load(open(os.path.join(BASE, 'review-games-s4.json')))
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
    # 手数口径：ply 为半步序号（1起）；按全程进度粗分开/中/残
    frac = ply / max(total, 1)
    return 'opening' if frac <= 0.25 else ('middlegame' if frac <= 0.7 else 'endgame')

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

def run_probe(moves_prefix, actual_uci, best20_uci):
    board, seen = board_after(moves_prefix)
    out = {}
    for d in (5, 6, 7):
        eng = ev.Engine(depth=d, time_limit=PROBE_TL[d])
        t = time.time()
        mv, score = eng.best_move(board[:], 'r', seen=set(seen))
        pick = ev.move_to_uci(mv) if mv else None
        root = {ev.move_to_uci(m): v for v, m in eng._root_scores}
        out[f'd{d}'] = {'pick': pick, 'score': score, 'nodes': eng.nodes,
                        'seconds': round(time.time() - t, 2),
                        'completed_depth': eng.last_stats.get('completed_depth'),
                        'flip': pick != actual_uci,
                        'pick_is_best20': pick == best20_uci,
                        'actual_root_score': root.get(actual_uci),
                        'actual_root_rank': (sorted(root.values(), reverse=True).index(root[actual_uci]) + 1) if actual_uci in root else None}
    eng = ev.Engine(depth=7, time_limit=PROBE_TL[7], mate_scan=False)
    t = time.time()
    mv, score = eng.best_move(board[:], 'r', seen=set(seen))
    pick = ev.move_to_uci(mv) if mv else None
    out['d7_noscan'] = {'pick': pick, 'score': score, 'nodes': eng.nodes,
                        'seconds': round(time.time() - t, 2),
                        'completed_depth': eng.last_stats.get('completed_depth'),
                        'flip': pick != actual_uci}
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
    our = 'r' if g['our_color'] in ('r', 'red') else 'b'
    sign = 1 if our == 'r' else -1
    rows = []
    for i, m in enumerate(moves):
        side = 'r' if i % 2 == 0 else 'b'
        if side != our: continue
        leak = sign * (evals[i] - evals[i + 1])
        lg = g['log'][i] if i < len(g['log']) else {}
        rows.append({'ply': i + 1, 'move_no': i // 2 + 1, 'move': m,
                     'piece': lg.get('piece'), 'capture': lg.get('capture'),
                     'in_check_before': lg.get('in_check_before'),
                     'our_eval_red_before': lg.get('our_eval_red_before'),
                     'eval_before_our': sign * evals[i], 'eval_after_our': sign * evals[i + 1],
                     'eval_red_before': evals[i], 'eval_red_after': evals[i + 1],
                     'leak': leak, 'best': bests[i], 'pv': None})
    # depth20 复核大漏（每局最多 6 手）
    big = sorted([r for r in rows if r['leak'] > BIG], key=lambda r: -r['leak'])[:6]
    for r in big:
        i = r['ply'] - 1
        b20, s20, pv20, _ = pk.search(moves[:i], RECHECK)
        side_next = 'b' if our == 'r' else 'r'
        _, s_act, pv_act, _ = pk.search(moves[:i + 1], RECHECK)
        e_act = term_red(side_next) if s_act is None else to_red(s_act, side_next)
        _, s_best, _, _ = pk.search(moves[:i] + [b20], RECHECK)
        e_best = term_red(side_next) if s_best is None else to_red(s_best, side_next)
        r['recheck'] = {'best20': b20, 'pv20': pv20[:6], 'pv_after_actual20': pv_act[:6],
                        'eval20_before_our': sign * to_red(s20, our),
                        'leak20': sign * (to_red(s20, our) - e_act),
                        'eval20_after_actual_our': sign * e_act,
                        'eval20_after_best_our': sign * e_best,
                        'gain20_best_vs_actual': sign * (e_best - e_act)}
        bp, bc = piece_at(moves[:i], b20)
        r['best_piece'] = bp; r['best_capture'] = bc
    # ---- 不归点定位 ----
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
    if nr_idx is not None:
        r = rows[nr_idx]
        i = r['ply'] - 1
        piece, cap = piece_at(moves[:i], r['move'])
        noreturn = {'ply': r['ply'], 'move_no': r['move_no'], 'move': r['move'],
                    'piece': piece, 'capture': cap, 'kind': nr_kind,
                    'leak': r['leak'], 'leak20': r['recheck']['leak20'] if 'recheck' in r else None,
                    'eval_before_our': r['eval_before_our'], 'eval_after_our': r['eval_after_our'],
                    'best16': r['best'],
                    'best20': r['recheck']['best20'] if 'recheck' in r else None,
                    'eval20_after_best_our': r['recheck']['eval20_after_best_our'] if 'recheck' in r else None,
                    'phase': phase_of(r['ply'], n)}
        # ---- 深度探针 ----
        best20 = noreturn['best20'] or r['best']
        noreturn['probe'] = run_probe(moves[:i], r['move'], best20)
        # ---- 未翻转归类证据 ----
        p = noreturn['probe']
        if not p['d7']['flip']:
            cls = []
            if noreturn['eval20_after_best_our'] is not None and noreturn['eval20_after_best_our'] <= -300:
                cls.append('already_lost: 正招后仍≤-300，不归点定位偏晚，局面已死')
            if p['d7']['actual_root_score'] is not None and p['d7']['actual_root_score'] >= -100:
                cls.append('eval_blind: depth7 根评分仍认为坏手不差（≥-100），评估误判')
            if p['d7_noscan']['flip'] and not p['d7']['flip']:
                cls.append('scan_override: 关 mate_scan 时 depth7 翻转，开扫描反被罚分拉回坏手')
            pv_act = r['recheck']['pv_after_actual20'] if 'recheck' in r else []
            noreturn['noflip_class'] = cls
            noreturn['pv_after_actual20'] = pv_act
    return {'tag': g['tag'], 'idx': g['idx'], 'our_color': our, 'opening': g['opening'],
            'plies': n, 'result': g['result'], 'evals_red': evals, 'our_moves': rows,
            'noreturn': noreturn}

def main():
    games = load_games()
    pk = Pika()
    try:
        for g in games:
            out = os.path.join(BASE, f"review-s4-{g['tag']}-game-{g['idx']}.json")
            if os.path.exists(out):
                print('skip', out, flush=True); continue
            t = time.time()
            rec = review_one(pk, g)
            tmp = out + '.tmp'
            json.dump(rec, open(tmp, 'w'), ensure_ascii=False)
            os.replace(tmp, out)
            nr = rec['noreturn']
            info = ''
            if nr:
                p = nr['probe']
                info = (f"nr ply={nr['ply']} {nr['move']} leak={nr['leak']} kind={nr['kind']} "
                        f"flip d5={p['d5']['flip']} d6={p['d6']['flip']} d7={p['d7']['flip']}")
            print(f"done {g['tag']} #{g['idx']} plies={rec['plies']} {time.time()-t:.0f}s {info}", flush=True)
    finally:
        pk.close()

if __name__ == '__main__':
    main()
