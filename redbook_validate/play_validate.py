#!/usr/bin/env python3
"""r44 红库验证对打：同一起点局面打两臂，库臂 vs 纯搜索，对手都是限强皮卡鱼 1800。

一对 = 同一局面两局，永远同分片同 worker 先后打完，臂序按 pos_id 哈希
随机（机器漂移/热降频不许系统性偏向一臂）。对手没种子选项，所以两臂
的对手随机性独立——配对消掉的是局面难易，消不掉对手噪声，这笔账
README 里算过，线级只读方向。

用法：play_validate.py --book red-book.json --positions positions.json --repo .
      --elo-bin pika-elo/pikafish --shard 0/50 --workers 2 --out-dir out-0
"""
import argparse, hashlib, json, os, sys, time
from multiprocessing import Pool
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import redbook_common as C

AP = argparse.ArgumentParser()
AP.add_argument('--book', required=True); AP.add_argument('--positions', required=True)
AP.add_argument('--repo', default='.'); AP.add_argument('--elo-bin', default='pika-elo/pikafish')
AP.add_argument('--shard', default='0/1'); AP.add_argument('--workers', type=int, default=2)
AP.add_argument('--out-dir', required=True)
AP.add_argument('--nodes', type=int, default=C.GAME_NODES)
AP.add_argument('--movetime', type=int, default=C.OPP_MOVETIME_MS)
AP.add_argument('--limit', type=int, default=0, help='只打前 N 对（烟雾用）')
AP.add_argument('--skip-attest', action='store_true')
A = AP.parse_args()
E = CE = BOOK = ATTEST = None

def init(book, attest):
    global E, CE, BOOK, ATTEST
    E, CE = C.setup_repo(A.repo); BOOK, ATTEST = book, attest

def play_pair(p):
    fn = os.path.join(A.out_dir, f"pair-{p['pos_id']}.json")
    if os.path.exists(fn): return json.load(open(fn))
    order = ['book', 'search'] if int(hashlib.sha256(p['pos_id'].encode()).hexdigest(), 16) % 2 else ['search', 'book']
    games = {}
    for arm in order:
        games[arm] = C.play_from(E, CE, p['history'], arm, BOOK, A.elo_bin,
                                 nodes=A.nodes, movetime=A.movetime)
    checks = {
        'book_arm_first_is_book_move': games['book']['first_our_move'] == p.get('book_move'),
        'search_arm_first_matches_gen': (None if p.get('engine_move') is None
            else games['search']['first_our_move'] == p['engine_move']),
        'search_arm_book_moves_zero': games['search']['book_moves'] == 0,
        'history_prefix_ok': all(g['moves'][:len(p['history'])] == p['history'] for g in games.values()),
    }
    out = {'pos_id': p['pos_id'], 'line': p['line'], 'line_name': p.get('line_name'),
           'fen': p['fen'], 'history': p['history'], 'start_ply': p['start_ply'],
           'book_move': p.get('book_move'), 'engine_move_gen': p.get('engine_move'),
           'arm_order': order, 'games': games,
           'paired_diff': games['book']['our_score'] - games['search']['our_score'],
           'checks': checks, 'attest': ATTEST}
    if not all(v for v in checks.values() if v is not None):
        print(f"CHECK FAIL {p['pos_id']} {checks}", flush=True)
    tmp = fn + f'.tmp{os.getpid()}'
    json.dump(out, open(tmp, 'w'), ensure_ascii=False); os.replace(tmp, fn)
    print(f"{p['pos_id']} ply{p['start_ply']} book={games['book']['result']}/{games['book']['reason']}"
          f"({games['book']['plies']}p,{games['book']['book_moves']}书着,{games['book']['seconds']}s)"
          f" search={games['search']['result']}/{games['search']['reason']}"
          f"({games['search']['plies']}p,{games['search']['seconds']}s) diff={out['paired_diff']:+.1f}", flush=True)
    return out

def main():
    book, bmeta = C.load_book(A.book)
    d = json.load(open(A.positions)); pos = d['positions']
    if d.get('meta', {}).get('book_sha256') and d['meta']['book_sha256'] != C.sha256_of(A.book):
        sys.exit('拒跑：局面清单是拿另一版库生成的（book_sha256 对不上），重新生成清单')
    attest = {'book_n': len(book), 'book_sha256': C.sha256_of(A.book), 'book_meta': bmeta,
              'positions_meta': d.get('meta'), 'nodes': A.nodes, 'movetime_ms': A.movetime}
    if not A.skip_attest:
        _, ce = C.setup_repo(A.repo)
        attest['engine'] = C.attest_engine(ce, A.nodes)
        attest['opponent'] = C.attest_opponent(A.elo_bin)
        print('ATTESTED', json.dumps(attest['engine'], ensure_ascii=False)[:300], flush=True)
    si, st = (int(x) for x in A.shard.split('/'))
    # 按线内序号轮转分片：每片各线都有份，单片时长不被某条长线拖住
    by = {}
    for p in pos: by.setdefault(p['line'], []).append(p)
    ordered = [by[l][i] for i in range(max(len(v) for v in by.values()))
               for l in sorted(by) if i < len(by[l])]
    mine = ordered[si::st][:A.limit] if A.limit else ordered[si::st]
    os.makedirs(A.out_dir, exist_ok=True)
    print(f'play {si}/{st}: {len(mine)} pairs ({len(mine)*2} games), nodes={A.nodes}', flush=True)
    t0 = time.time()
    with Pool(A.workers, initializer=init, initargs=(book, attest)) as p:
        res = p.map(play_pair, mine, chunksize=1)
    w = lambda a, s: sum(r['games'][a]['our_score'] == s for r in res)
    print(f"DONE shard {si}/{st}: {len(res)} pairs in {round(time.time()-t0)}s | "
          f"book {w('book',1.0)}W {w('book',.5)}D {w('book',0.0)}L | "
          f"search {w('search',1.0)}W {w('search',.5)}D {w('search',0.0)}L", flush=True)

if __name__ == '__main__':
    main()
