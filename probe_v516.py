#!/usr/bin/env python3
"""v5.16 探针（第二十轮）：第十九轮 15 个唯一不归点局面 + 执黑轮 3 个老探针局。

- 阶段4 局面集：probe-s4-positions.json（自 review-s4-probe-2026-12-16 抽取，
  逐项与第十九轮清单核对）。咱执红，局面 = moves_prefix 之后。
- 对照 v5.15 同口径：depth6/6s、旧 mate_scan（350 罚分式）。
- 主测 v5.16 定版：depth6/6s、mate_scan 改型 + 根同分复核（use_book 关，
  探针只测根选着；对局验证仍走原开局库口径）。
- 诊断 v5.16 无时限：depth6/time_limit=None，分开时限截断的影响。
- 老探针局（咱执黑）：blk3#2 ply58 将e9d9 / blk3#31 ply24 马g7e8 /
  blk2#44 ply56 车h0g0，只跑 v5.15 对照与 v5.16 定版两档（口径同 probe_mate）。

过关口径（长青拍板）：15 局坏手被选 ≤2（≥13/15 避开）；
blk3#2、blk3#31 不回退（仍避开坏手）；blk2#44 静步成杀为已知未过项，只记录。
分片：PROBE_SHARD_INDEX/PROBE_SHARD_TOTAL 按用例序号取模。
用法: python3 probe_v516.py
"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('EVAL_NEW', '')
os.environ.setdefault('EVAL_ABLATE', '')
import engine_v515 as e15
import engine_v516 as e16

BASE = os.path.dirname(os.path.abspath(__file__))
BLACK_CASES = [('blk3', 2, 58), ('blk3', 31, 24), ('blk2', 44, 56)]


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


def run_cfg(ev, eng, board, color, seen, bad, best):
    t0 = time.time()
    mv, score = eng.best_move(board[:], color,
                              seen=set(seen) if seen is not None else None)
    pick = ev.move_to_uci(mv) if mv else None
    root = sorted(((v, ev.move_to_uci(m)) for v, m in eng._root_scores),
                  reverse=True)
    st = eng.last_stats
    return {'pick': pick, 'score': score, 'picked_bad': pick == bad,
            'picked_best': pick == best,
            'seconds': round(time.time() - t0, 2),
            'completed_depth': st.get('completed_depth'),
            'nodes': eng.nodes,
            'mate_scan_worst': st.get('mate_scan_worst'),
            'root_tie_group': st.get('root_tie_group'),
            'root_rechecked': st.get('root_rechecked'),
            'root_deepened': st.get('root_deepened'),
            'root_band': st.get('root_band'),
            'root_top5': [[u, v] for v, u in root[:5]],
            'bad_root_score': dict((u, v) for v, u in root).get(bad),
            'best_root_score': dict((u, v) for v, u in root).get(best)}


def s4_case(pos):
    board, seen = board_seen(e16, pos['moves_prefix'])
    bad, best = pos['bad'], pos['best20']
    rec = {'kind': 's4', 'idx': pos['idx'], 'ply': pos['ply'],
           'bad': bad, 'best20': best, 'leak20': pos['leak20']}
    rec['v515_d6'] = run_cfg(e15, e15.Engine(depth=6, time_limit=6.0,
                                             use_book=False),
                             board, 'r', seen, bad, best)
    print('s4', pos['idx'], 'v515', rec['v515_d6']['pick'],
          'bad' if rec['v515_d6']['picked_bad'] else 'ok', flush=True)
    rec['v516_ship'] = run_cfg(e16, e16.Engine(depth=6, time_limit=6.0,
                                               use_book=False),
                               board, 'r', seen, bad, best)
    print('s4', pos['idx'], 'v516', rec['v516_ship']['pick'],
          'bad' if rec['v516_ship']['picked_bad'] else 'ok', flush=True)
    rec['v516_notl'] = run_cfg(e16, e16.Engine(depth=6, time_limit=None,
                                               use_book=False),
                               board, 'r', seen, bad, best)
    print('s4', pos['idx'], 'v516_notl', rec['v516_notl']['pick'],
          'bad' if rec['v516_notl']['picked_bad'] else 'ok', flush=True)
    return rec


def black_case(tag, idx, ply, games, reviews):
    g = games[(tag, idx)]
    rev = reviews[(tag, idx)]
    row = next(r for r in rev['our_moves'] if r['ply'] == ply)
    bad, best = row['move'], row['best']
    board = board_plain(e16, g['moves'][:ply - 1])
    color = g['our_color']
    rec = {'kind': 'black', 'tag': tag, 'idx': idx, 'ply': ply,
           'bad': bad, 'best': best}
    rec['v515_d6'] = run_cfg(e15, e15.Engine(depth=6, time_limit=6.0,
                                             use_book=False),
                             board, color, None, bad, best)
    print(tag, idx, 'v515', rec['v515_d6']['pick'],
          'bad' if rec['v515_d6']['picked_bad'] else 'ok', flush=True)
    rec['v516_ship'] = run_cfg(e16, e16.Engine(depth=6, time_limit=6.0,
                                               use_book=False),
                               board, color, None, bad, best)
    print(tag, idx, 'v516', rec['v516_ship']['pick'],
          'bad' if rec['v516_ship']['picked_bad'] else 'ok', flush=True)
    return rec


def main():
    si = int(os.environ.get('PROBE_SHARD_INDEX', '0'))
    st = int(os.environ.get('PROBE_SHARD_TOTAL', '1'))
    positions = json.load(open(os.path.join(BASE, 'probe-s4-positions.json')))
    games = {(g['tag'], g['idx']): g
             for g in json.load(open(os.path.join(BASE,
                                                  'review-games-v514.json')))}
    reviews = {}
    for fn in os.listdir(os.path.join(BASE, 'review-data')):
        d = json.load(open(os.path.join(BASE, 'review-data', fn)))
        reviews[(d['tag'], d['idx'])] = d
    cases = [('s4', p) for p in positions] + \
            [('black', c) for c in BLACK_CASES]
    mine = [c for i, c in enumerate(cases) if i % st == si]
    out = []
    for kind, c in mine:
        if kind == 's4':
            out.append(s4_case(c))
        else:
            out.append(black_case(c[0], c[1], c[2], games, reviews))
    fn = os.path.join(BASE, f'probe-v516-result-shard{si}of{st}.json')
    atomic_dump(out, fn)
    s4 = [r for r in out if r['kind'] == 's4']
    bad16 = sum(r['v516_ship']['picked_bad'] for r in s4)
    bad15 = sum(r['v515_d6']['picked_bad'] for r in s4)
    print(f'PROBE shard{si}/{st}: {len(out)} cases; s4 {len(s4)}: '
          f'v516_ship picked_bad={bad16}, v515_d6 picked_bad={bad15}',
          flush=True)


if __name__ == '__main__':
    main()
