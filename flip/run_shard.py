#!/usr/bin/env python3
"""Flip test shard: 650 positions x 3 arms.
base9    = locked config (see_mode 3), fixed depth 9
noprune9 = futility off + lmr2 off + lmr_off (legacy LMR also off), depth 9
deep12   = locked config, fixed depth 12 (+3)
Books off, no mate scan, no history/seen (TT cleared per search in cengine).
Usage: run_shard.py <shard> <nshards> <out.json>
"""
import sys, os, json, csv, time, pathlib, multiprocessing as mp
R = pathlib.Path(__file__).resolve().parent
E = None; ENGS = {}
def init():
    global E, ENGS
    sys.path.insert(0, str(R/'engine')); os.chdir(R/'engine')
    import cengine as ev; E = ev
    cfg = json.load(open(R/'config-locked.json'))
    def make(depth, **over):
        kw = dict(depth=depth, node_budget=0, time_limit=None, use_book=False,
                  red_book=False, black_book=False, mate_scan=False,
                  node_bank=False, **cfg)
        kw.update(over); return ev.Engine(**kw)
    ENGS = {'base9': make(9),
            'noprune9': make(9, futility=False, lmr2=False, lmr_off=True),
            'deep12': make(12)}
    # fingerprint: locked see3 depth5, measured locally on the patched copy
    # (lmr_off defaults off, so baseline must reproduce these exactly)
    fp = ["rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C5C1/9/RNBAKABNR w",
          "r1bakab1r/9/1cn4c1/p1p1p1p1p/9/9/P1P1P1P1P/1C2C4/9/RNBAKABNR w",
          "rnbakabnr/9/1c5c1/p1p1p1p1p/9/2P3P2/P3P3P/1C5C1/9/RNBAKABNR w",
          "r1b1ka1n1/4a3r/2n1bc3/p5p1p/2p1c4/2P1P4/P3N1P1P/1C4N2/9/R1BAKAB1R w"]
    e5 = make(5); got = []
    for fen in fp:
        b, t = ev.parse_fen(fen); mv, sc = e5.best_move(list(b), t)
        got.append(e5.last_stats['nodes'])
    assert got == [93727, 47712, 95736, 10143], f'fingerprint {got}'
def work(r):
    out = dict(idx=int(r['idx']))
    for name, eng in ENGS.items():
        b, t = E.parse_fen(r['fen']); t0 = time.perf_counter()
        mv, sc = eng.best_move(list(b), t)
        st = eng.last_stats
        out[name] = dict(move=E.move_to_uci(mv) if mv else None, score=sc,
                         nodes=st['nodes'], depth=st.get('completed_depth'),
                         seconds=round(time.perf_counter()-t0, 3),
                         prune=st.get('prune_counters'))
        assert out[name]['move'], (r['idx'], name)
        if name == 'noprune9':
            assert all(v == 0 for v in out[name]['prune'].values()), out[name]['prune']
    print(r['idx'], r['kind'], r['group'],
          [out[a]['move'] for a in ENGS], [out[a]['nodes'] for a in ENGS], flush=True)
    return out
if __name__ == '__main__':
    shard, nshards, outp = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
    rows = list(csv.DictReader(open(R/'positions.csv')))
    items = [r for r in rows if int(r['idx']) % nshards == shard]
    procs = int(os.environ.get('PROCS', '4'))
    with mp.Pool(procs, initializer=init) as p:
        res = list(p.imap_unordered(work, items))
    res.sort(key=lambda x: x['idx'])
    pathlib.Path(outp).parent.mkdir(parents=True, exist_ok=True)
    json.dump(res, open(outp, 'w'))
    print('wrote', outp, len(res), 'nodes', sum(x[a]['nodes'] for x in res for a in ('base9','noprune9','deep12')))
