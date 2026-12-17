#!/usr/bin/env python3
"""第41轮根层审计：整局重放 + 皮卡鱼深度16亏分评测。

重放口径照 run_match_r35.py / run_calib_ucielo_r41.py 的 play_one
（预注册第二节）：首着强制开局着单列；seen=set(截至当前含当前全部
FEN)；显式 max_nodes=6049792；kwargs 同清单。亏分评测对所有
选着!=PV 的搜索步，searchmoves 深度16，每局面干净协议。
"""
import argparse, ctypes, json, os, subprocess, sys, time
from multiprocessing import Pool

BUD = 6049792
KW = dict(depth=99, time_limit=None, tt_mode='flat', mate_scan=True,
          use_book=True, node_budget=BUD, tmfix=True, qsfix=True,
          lazyeval=False)
CFG = {}


class PFish:
    def __init__(self, path):
        self.p = subprocess.Popen([path], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True,
                                  bufsize=1, cwd=os.path.dirname(path))
        self.send('uci'); self.wait('uciok')
        self.send('setoption name Threads value 1')
        self.send('setoption name Hash value 128')
        self.send('isready'); self.wait('readyok')

    def send(self, s):
        self.p.stdin.write(s + '\n'); self.p.stdin.flush()

    def wait(self, t):
        while True:
            l = self.p.stdout.readline()
            if not l:
                raise RuntimeError('pikafish exited')
            if t in l:
                return l

    def eval_move(self, fen, mv):
        """干净协议 + searchmoves 深度16。分数为走子方（我方）视角。"""
        self.send('ucinewgame')
        self.send('setoption name Clear Hash')
        self.send('isready'); self.wait('readyok')
        self.send(f'position fen {fen}')
        self.send(f'go depth 16 searchmoves {mv}')
        cp = mate = None; ld = 0; bound = None; best = None
        while True:
            l = self.p.stdout.readline()
            if not l:
                raise RuntimeError('pikafish mid-search')
            if l.startswith('info') and ' score ' in l:
                a = l.split()
                try:
                    d = int(a[a.index('depth') + 1])
                    i = a.index('score'); k = a[i + 1]; v = int(a[i + 2])
                except Exception:
                    continue
                if d >= ld:
                    ld = d
                    cp, mate = (v, None) if k == 'cp' else (None, v)
                    bound = ('upperbound' if 'upperbound' in a else
                             'lowerbound' if 'lowerbound' in a else None)
            if l.startswith('bestmove'):
                best = l.split()[1] if len(l.split()) > 1 else '(none)'
                break
        if mate is not None:
            clipped = 2000 if mate > 0 else -2000
        elif cp is not None:
            clipped = max(-2000, min(2000, cp))
        else:
            raise RuntimeError(f'no score for {fen} {mv}')
        return {'cp': cp, 'mate': mate, 'cp_clipped': clipped,
                'depth': ld, 'bound': bound, 'bestmove': best}


def make_engine():
    import cengine
    eng = cengine.Engine(**KW)
    lib = ctypes.CDLL(CFG['instr_so'])
    orig = eng._lib
    for name in ('cs_root', 'cs_reset', 'cs_seen_clear', 'cs_seen_add',
                 'cs_set_flags', 'cs_last_salvaged', 'cs_last_main_frac',
                 'cs_iter_times', 'cs_counters'):
        f = getattr(lib, name); o = getattr(orig, name)
        f.restype = o.restype; f.argtypes = o.argtypes
    lib.cs_audit_json.restype = ctypes.c_char_p
    lib.cs_audit_json.argtypes = []
    eng._lib = lib
    return eng


def replay_game(g):
    import cengine as ev
    import run_stage3_v514 as s3
    eng = make_engine()
    lib = eng._lib
    ours = 'r' if g['our_color'] == 'red' else 'b'
    moves = g['moves']
    seen = {}
    steps = []
    pf = None
    t0 = time.time()
    for i in range(len(moves)):
        turn = 'r' if i % 2 == 0 else 'b'
        board = s3.board_after(moves[:i])
        key = ev.to_fen(board, turn)
        seen[key] = seen.get(key, 0) + 1
        if turn != ours:
            continue
        ply = i + 1
        if i == 0:
            steps.append({'ply': ply, 'fen': key, 'recorded': moves[i],
                          'kind': 'forced_opening'})
            continue
        move, score = eng.best_move(board, turn, seen=set(seen),
                                    max_nodes=BUD)
        st = dict(eng.last_stats)
        uci = ev.move_to_uci(move) if move else None
        tele = g['telemetry'].get(str(ply))
        step = {'ply': ply, 'fen': key, 'recorded': moves[i],
                'replay': uci, 'score': score,
                'book': bool(st.get('book')), 'nodes': st.get('nodes'),
                'completed': st.get('completed_depth'),
                'salvaged': st.get('salvaged'),
                'telemetry_recorded': tele,
                'mismatch_move': uci != moves[i],
                'mismatch_nodes': bool(tele) and
                    st.get('nodes') != tele.get('nodes'),
                'mismatch_completed': bool(tele) and
                    st.get('completed_depth') != tele.get('completed_depth'),
                'mismatch_book': bool(tele) and
                    bool(st.get('book')) != bool(tele.get('book'))}
        if step['book']:
            step['kind'] = 'book'
        else:
            step['kind'] = 'search'
            a = json.loads(lib.cs_audit_json().decode())

            def U(m):
                return ev.move_to_uci((m // 90, m % 90)) if m is not None and m >= 0 else None
            a['pv'] = U(a['pv']); a['pick'] = U(a['pick'])
            a['rs'] = [[U(r[0])] + r[1:] for r in a['rs']]
            a['cands'] = [{'move': U(c[0]), 'init': c[1], 'threat': c[2],
                           'pool': c[3], 'group': c[4], 'band': c[5],
                           'final': c[6], 'has_exact_raw': c[7],
                           'exact_raw': c[8]} for c in a['cands']]
            step['audit'] = a
            step['root_stats'] = {k: st.get(k) for k in
                ('mate_scan_worst', 'root_tie_group', 'root_rechecked',
                 'root_deepened', 'root_recheck_aborted', 'root_band')
                if k in st}
        steps.append(step)
    # 亏分评测：所有选着 != PV 的搜索步
    if CFG.get('pikafish'):
        todo = [s for s in steps if s['kind'] == 'search'
                and s['audit']['select_ran']
                and s['replay'] != s['audit']['pv']]
        if todo:
            pf = PFish(CFG['pikafish'])
            for s in todo:
                s['pika16'] = {
                    'pv': pf.eval_move(s['fen'], s['audit']['pv']),
                    'sel': pf.eval_move(s['fen'], s['replay'])}
            pf.send('quit')
    return {'dataset': g['dataset'], 'our_color': g['our_color'],
            'opening': g['opening'], 'game_index': g['game_index'],
            'plies': len(moves), 'steps': steps,
            'seconds': round(time.time() - t0, 1)}


def init(cfg, repo):
    CFG.update(cfg)
    sys.path.insert(0, repo)
    os.chdir(repo)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--games', required=True)
    ap.add_argument('--repo', required=True)
    ap.add_argument('--instr-so', required=True)
    ap.add_argument('--pikafish', default='')
    ap.add_argument('--shard', type=int, default=0)
    ap.add_argument('--shards', type=int, default=1)
    ap.add_argument('--pool', type=int, default=4)
    ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    games = json.load(open(a.games))
    mine = [g for i, g in enumerate(games) if i % a.shards == a.shard]
    if a.limit:
        mine = mine[:a.limit]
    cfg = {'instr_so': os.path.abspath(a.instr_so),
           'pikafish': os.path.abspath(a.pikafish) if a.pikafish else ''}
    print(f'shard {a.shard}/{a.shards}: {len(mine)} games', flush=True)
    t0 = time.time(); out = []
    with Pool(a.pool, initializer=init, initargs=(cfg, a.repo)) as p:
        for n, r in enumerate(p.imap_unordered(replay_game, mine), 1):
            out.append(r)
            mm = sum(1 for s in r['steps'] if s.get('mismatch_move'))
            print(f"{n}/{len(mine)} {r['dataset']} {r['our_color']} "
                  f"#{r['game_index']} steps={len(r['steps'])} "
                  f"mismatch={mm} {r['seconds']}s "
                  f"elapsed={round(time.time()-t0)}s", flush=True)
    json.dump(out, open(a.out, 'w'), ensure_ascii=False,
              separators=(',', ':'))
    print('done', len(out), 'elapsed', round(time.time() - t0), flush=True)
