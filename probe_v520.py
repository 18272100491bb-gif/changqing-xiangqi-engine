#!/usr/bin/env python3
"""v5.20 探针（第二十七轮）：执黑13 + 执红15 + 老探针3，共31例。

- 执黑13：probe-blk4-positions.json（自第二十三轮复盘抽取：v5.16 执黑
  lv4 13 局败局不归点，咱执黑，局面 = moves_prefix 之后，seen=None，
  与执黑老探针同口径）。
- 执红15：probe-s4-positions.json（第十九轮阶段4 唯一不归点，咱执红，
  board_seen 口径同 probe_v516）。
- 老探针3（咱执黑）：blk3#2 ply58 将e9d9 / blk3#31 ply24 马g7e8 /
  blk2#44 ply56 车h0g0（数据 review-games-v514.json + review-data/）。
- 对照 v5.18 定版：depth6/8s（池 top-12 全窗打实 + C 阶段 2 层
  必杀扫描否决 + group=1 独走 +2 确认 + 预算 50/68/80/100 切分）。
- 主测 v5.20 定版：depth6/8s（v5.18 机制 + v5.19 三项改动修三处
  错：截断封顶改带底之下、salvage 全池保守序挑战、+3 门槛 >60 /
  次名补确认门槛 >100）。
  两档均 use_book=False，只测根选着。
- blk4#43 额外记录 v5.20 的 root_pick_path 与池内 top-12 的
  threat 表（核回退路径是否实际生效）。

过关线（长青拍板）：执黑坏手被选 ≤2（blk4#41 已死局不计入失败数、
选点照报）；执红15 坏手被选 ≤2（不许治黑伤红）；blk3#2、blk3#31
不回退；blk2#44 只记录。
分片：PROBE_SHARD_INDEX/PROBE_SHARD_TOTAL 按用例序号取模。
用法: python3 probe_v520.py
"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('EVAL_NEW', '')
os.environ.setdefault('EVAL_ABLATE', '')
import engine_v518 as e18
import engine_v520 as e20

BASE = os.path.dirname(os.path.abspath(__file__))
BLACK_CASES = [('blk3', 2, 58), ('blk3', 31, 24), ('blk2', 44, 56)]
STAT_KEYS = ('completed_depth', 'mate_scan_worst', 'root_pool',
             'root_tie_group', 'root_rechecked', 'root_deepened',
             'root_solo_deep2', 'root_solo_deep3', 'root_solo_drop',
             'root_runnerup_deep2', 'root_a_truncated', 'root_salvage', 'root_salvage_fb',
             'root_pick_path', 'root_exact_aborted', 'root_deep_aborted',
             'root_recheck_aborted', 'mate_scan2_checked',
             'mate_scan2_vetoed', 'mate_scan2_aborted', 'root_band')


def atomic_dump(obj, fn):
    tmp = fn + f'.tmp{os.getpid()}'
    with open(tmp, 'w') as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, fn)


def board_seen(ev, moves_prefix):
    board, _ = ev.parse_fen(ev.START_FEN)
    seen = set()
    b = board[:]
    seen.add(ev.to_fen(b, 'r'))
    for i, m in enumerate(moves_prefix):
        mv = ev.uci_to_move(m)
        b[mv[1]] = b[mv[0]]; b[mv[0]] = None
        seen.add(ev.to_fen(b, 'b' if i % 2 == 0 else 'r'))
    return b, seen


def board_plain(ev, moves_prefix):
    b, _ = ev.parse_fen(ev.START_FEN)
    for u in moves_prefix:
        f, t = ev.uci_to_move(u)
        b[t] = b[f]; b[f] = None
    return b


def run_cfg(ev, eng, board, color, seen, bad, best, dump_threats=False):
    t0 = time.time()
    mv, score = eng.best_move(board[:], color,
                              seen=set(seen) if seen is not None else None)
    pick = ev.move_to_uci(mv) if mv else None
    root = sorted(((v, ev.move_to_uci(m)) for v, m in eng._root_scores),
                  reverse=True)
    st = eng.last_stats
    rec = {'pick': pick, 'score': score, 'picked_bad': pick == bad,
           'picked_best': pick == best,
           'seconds': round(time.time() - t0, 2),
           'nodes': eng.nodes,
           'root_top5': [[u, v] for v, u in root[:5]],
           'bad_root_score': dict((u, v) for v, u in root).get(bad),
           'best_root_score': dict((u, v) for v, u in root).get(best)}
    for k in STAT_KEYS:
        rec[k] = st.get(k)
    if dump_threats:
        th = {}
        for v, m in eng._root_scores[:12]:
            b2 = board[:]
            b2[m[1]] = b2[m[0]]; b2[m[0]] = None
            th[ev.move_to_uci(m)] = eng._mate_threat(b2, color)
        rec['pool_threats'] = th
    return rec


def do_case(kind, idx, board, color, seen, bad, best, extra=None):
    rec = {'kind': kind, 'idx': idx, 'bad': bad, 'best20': best}
    if extra:
        rec.update(extra)
    rec['v518'] = run_cfg(e18, e18.Engine(depth=6, time_limit=8.0,
                                          use_book=False),
                          board, color, seen, bad, best)
    print(kind, idx, 'v518', rec['v518']['pick'],
          'bad' if rec['v518']['picked_bad'] else 'ok',
          f"{rec['v518']['seconds']}s", flush=True)
    rec['v520'] = run_cfg(e19, e20.Engine(depth=6, time_limit=8.0,
                                          use_book=False),
                          board, color, seen, bad, best,
                          dump_threats=(kind == 'blk4' and idx == 43))
    print(kind, idx, 'v520', rec['v520']['pick'],
          'bad' if rec['v520']['picked_bad'] else 'ok',
          f"{rec['v520']['seconds']}s",
          'path=' + str(rec['v520'].get('root_pick_path')), flush=True)
    return rec


def main():
    si = int(os.environ.get('PROBE_SHARD_INDEX', '0'))
    st = int(os.environ.get('PROBE_SHARD_TOTAL', '1'))
    cases = []
    for p in json.load(open(os.path.join(BASE, 'probe-blk4-positions.json'))):
        board = board_plain(e19, p['moves_prefix'])
        cases.append(('blk4', p['idx'], board, 'b', None, p['bad'],
                      p['best20'], {'ply': p['ply'],
                                    'leak20': p['leak20']}))
    for p in json.load(open(os.path.join(BASE, 'probe-s4-positions.json'))):
        board, seen = board_seen(e19, p['moves_prefix'])
        cases.append(('s4', p['idx'], board, 'r', seen, p['bad'],
                      p['best20'], {'ply': p['ply'],
                                    'leak20': p['leak20']}))
    games = {(g['tag'], g['idx']): g
             for g in json.load(open(os.path.join(BASE,
                                                  'review-games-v514.json')))}
    reviews = {}
    for fn in os.listdir(os.path.join(BASE, 'review-data')):
        d = json.load(open(os.path.join(BASE, 'review-data', fn)))
        reviews[(d['tag'], d['idx'])] = d
    for tag, idx, ply in BLACK_CASES:
        g = games[(tag, idx)]
        rev = reviews[(tag, idx)]
        row = next(r for r in rev['our_moves'] if r['ply'] == ply)
        board = board_plain(e19, g['moves'][:ply - 1])
        cases.append((tag, idx, board, g['our_color'], None,
                      row['move'], row['best'], {'ply': ply}))
    mine = [c for i, c in enumerate(cases) if i % st == si]
    out = [do_case(*c) for c in mine]
    fn = os.path.join(BASE, f'probe-v520-result-shard{si}of{st}.json')
    atomic_dump(out, fn)
    for kind in ('blk4', 's4', 'blk3', 'blk2'):
        rs = [r for r in out if r['kind'] == kind]
        if rs:
            print(f"PROBE shard{si}/{st} {kind} {len(rs)}: "
                  f"v518 bad={sum(r['v518']['picked_bad'] for r in rs)}, "
                  f"v520 bad={sum(r['v520']['picked_bad'] for r in rs)}",
                  flush=True)


if __name__ == '__main__':
    main()
