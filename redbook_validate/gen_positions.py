#!/usr/bin/env python3
"""生成红库验证的起点局面清单：限强对手实走模拟，取每条轨迹的第一个分叉点。

为什么这么选（详见 README）：红方全程跟库走、黑方让 UCI_Elo 1800 实走，
轨迹天然按真实到达频率来，冷门条目不会被均匀抽样抬高。起点取轨迹上
第一个「库着 != 搜索首选」的红方局面——这之前的着两臂本来就一样，
从这儿分叉正好量到这条轨迹的全部库效应，一局都不浪费在两臂同着上。
整条轨迹没分叉的（库没改变任何一手）不进清单，但计数留档：全场效应
≈ 分叉率 × 清单上的配对差，这个换算要靠它。

分叉判定用跟对局一模一样的引擎和节点数、银行清零、带历史 seen，
所以对局里无库臂的第一手应该逐字复现这里记的 engine_move，
play_validate.py 会逐对核这个，核不上标红。

用法：gen_positions.py --book red-book.json --repo . --elo-bin pika-elo/pikafish
      --sims 140 --target 100 --workers 2 --shard 0/8 --out positions-part-0.json
分片按 (线, 模拟序号) 切；--merge 模式把各片合成 positions.json 并按线截到 target。
退路（模拟跑不了时）：--from-entries entries.json 用建库 expand 的 n_seen
加权抽，条目要带 fen/moves/opening/n_seen。这个退路量的是建库当时的
对手分布、且没做分叉过滤，报告里必须明说用了退路。
"""
import argparse, collections, json, os, random, sys
from multiprocessing import Pool
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import redbook_common as C

AP = argparse.ArgumentParser()
AP.add_argument('--book'); AP.add_argument('--repo', default='.')
AP.add_argument('--elo-bin', default='pika-elo/pikafish')
AP.add_argument('--sims', type=int, default=140, help='每线模拟条数')
AP.add_argument('--target', type=int, default=100, help='每线要的起点数')
AP.add_argument('--workers', type=int, default=2)
AP.add_argument('--shard', default='0/1'); AP.add_argument('--out', required=True)
AP.add_argument('--lines', default=','.join(C.LINES))
AP.add_argument('--nodes', type=int, default=C.GAME_NODES)
AP.add_argument('--movetime', type=int, default=C.OPP_MOVETIME_MS)
AP.add_argument('--max-ply', type=int, default=24)
AP.add_argument('--seed', type=int, default=20261219)
AP.add_argument('--merge', nargs='*', help='合成模式：后面跟各片文件')
AP.add_argument('--from-entries', help='退路：建库 entries（含 n_seen）加权抽')
AP.add_argument('--skip-attest', action='store_true', help='只供本地烟雾（节点数改小了指纹照样该过，正常别加）')
A = AP.parse_args()
E = CE = BOOK = None

def init(book):
    global E, CE, BOOK
    E, CE = C.setup_repo(A.repo); BOOK = book

def simulate(task):
    line, idx = task
    opp = C.Opp(A.elo_bin)
    moves, seen, inbook = [line], {}, 0
    try:
        while len(moves) < A.max_ply:
            turn = 'r' if len(moves) % 2 == 0 else 'b'
            board = C.board_after(E, moves)
            if not E.legal_moves(board, turn):
                return {'line': line, 'sim': idx, 'outcome': 'no_moves', 'moves': moves, 'inbook_red': inbook}
            # seen 账跟对局回放一致：每一半步的局面都记
            seen = {}
            for i in range(len(moves) + 1):
                b = C.board_after(E, moves[:i]); t = 'r' if i % 2 == 0 else 'b'
                seen[E.to_fen(b, t)] = seen.get(E.to_fen(b, t), 0) + 1
            if turn == 'b':
                moves.append(opp.move(moves, A.movetime)); continue
            bm = C.book_move(E, BOOK, board, set(seen))
            if bm is None:
                return {'line': line, 'sim': idx, 'outcome': 'out_of_book_no_divergence',
                        'moves': moves, 'inbook_red': inbook, 'exit_ply': len(moves) + 1}
            inbook += 1
            eng = CE.Engine(**C.engine_kwargs(A.nodes)); eng._bank = 0
            mv, score = eng.best_move(list(board), 'r', seen=set(seen), max_nodes=0)
            em = CE.move_to_uci(mv) if mv else None
            if em != bm:
                return {'line': line, 'sim': idx, 'outcome': 'divergent',
                        'position': {'line': line, 'line_name': C.LINE_NAME.get(line, line),
                            'history': list(moves), 'fen': E.to_fen(board, 'r'),
                            'start_ply': len(moves) + 1, 'book_move': bm, 'engine_move': em,
                            'engine_score_stm': score, 'inbook_red_before': inbook - 1,
                            'sim': idx, 'source': 'elo1800_sim_first_divergence'}}
            moves.append(bm)
        return {'line': line, 'sim': idx, 'outcome': 'max_ply_no_divergence', 'moves': moves, 'inbook_red': inbook}
    finally:
        opp.close()

def finalize(rows, meta):
    """按线截到 target（模拟序号定序，先到先得，不看局面好坏），出清单 + 分叉率账。"""
    pos, stats = [], {}
    for line in sorted({r['line'] for r in rows}):
        rs = sorted([r for r in rows if r['line'] == line], key=lambda r: r['sim'])
        div = [r for r in rs if r['outcome'] == 'divergent']
        keep = div[:A.target]
        for i, r in enumerate(keep):
            pos.append({**r['position'], 'pos_id': f"{line}-{i:03d}"})
        fens = collections.Counter(p['fen'] for p in pos if p['line'] == line)
        stats[line] = {'sims': len(rs), 'divergent': len(div), 'kept': len(keep),
            'divergence_rate': round(len(div) / len(rs), 4) if rs else None,
            'outcomes': dict(collections.Counter(r['outcome'] for r in rs)),
            'unique_positions': len(fens), 'max_dup': max(fens.values()) if fens else 0,
            'start_ply_dist': dict(sorted(collections.Counter(
                p['start_ply'] for p in pos if p['line'] == line).items()))}
        if len(keep) < A.target:
            print(f"警告 {line} 只有 {len(keep)}/{A.target} 个起点：模拟加量重跑这一线，别拿别的线凑", flush=True)
    json.dump({'meta': meta, 'stats': stats, 'positions': pos}, open(A.out, 'w'), ensure_ascii=False, indent=1)
    print(json.dumps(stats, ensure_ascii=False, indent=1)); print('DONE', len(pos), 'positions ->', A.out)

def main():
    if A.merge:
        rows, meta = [], {}
        for f in A.merge:
            d = json.load(open(f)); rows += d['rows']; meta = d['meta']
        meta['merged_from'] = A.merge; finalize(rows, meta); return
    if A.from_entries:
        rng = random.Random(A.seed); entries = json.load(open(A.from_entries))
        if isinstance(entries, dict): entries = entries.get('new_entries') or entries.get('entries') or []
        rows = []
        for line in A.lines.split(','):
            es = [e for e in entries if e.get('opening') == line and e.get('moves')]
            if not es: print(f'警告 {line} 在 entries 里没条目'); continue
            w = [max(1, e.get('n_seen') or 1) for e in es]
            for i in range(A.target):
                e = rng.choices(es, weights=w)[0]
                rows.append({'line': line, 'sim': i, 'outcome': 'divergent', 'position': {
                    'line': line, 'line_name': C.LINE_NAME.get(line, line), 'history': e['moves'],
                    'fen': e['fen'], 'start_ply': len(e['moves']) + 1,
                    'book_move': e.get('book_move'), 'engine_move': None, 'sim': i,
                    'source': 'FALLBACK_n_seen_weighted_no_divergence_filter'}})
        finalize(rows, {'source': 'fallback_entries', 'entries': A.from_entries, 'seed': A.seed,
                        'warning': '退路口径：建库时的分布、没做分叉过滤，分叉率不可读'}); return
    book, bmeta = C.load_book(A.book)
    if not A.skip_attest:
        _, ce = C.setup_repo(A.repo); C.attest_engine(ce, A.nodes); C.attest_opponent(A.elo_bin)
    tasks = [(l, i) for l in A.lines.split(',') for i in range(A.sims)]
    si, st = (int(x) for x in A.shard.split('/')); mine = tasks[si::st]
    print(f'gen {si}/{st}: {len(mine)} sims, book {len(book)} entries, nodes={A.nodes}', flush=True)
    with Pool(A.workers, initializer=init, initargs=(book,)) as p:
        rows = p.map(simulate, mine, chunksize=1)
    meta = {'book': os.path.basename(A.book), 'book_n': len(book), 'book_meta': bmeta,
            'book_sha256': C.sha256_of(A.book), 'sims_per_line': A.sims, 'target_per_line': A.target,
            'nodes': A.nodes, 'opp_elo': C.OPP_ELO, 'opp_movetime_ms': A.movetime,
            'method': 'elo1800 real-play sim, red follows book, start=first book!=search node'}
    if st > 1:
        json.dump({'meta': meta, 'rows': rows}, open(A.out, 'w'), ensure_ascii=False)
        print('DONE part', len(rows), '->', A.out)
    else:
        finalize(rows, meta)

if __name__ == '__main__':
    main()
