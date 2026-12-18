#!/usr/bin/env python3
"""r44 qcheck 离线量：107 个贪吃局面，贪吃着/正招定深冷搜全窗精确分。
用法: measure.py depth Klist idx...  例 measure.py 9 0,1,2,3 0 1 2
产物 out-d{depth}/{i}.json（合并已有 K）"""
import sys, json, os, time, ctypes
REPO = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, REPO)
import cengine as ev
from cengine import _load, _encode
lib = _load()
lib.cs_diag_move_value.restype = ctypes.c_int
lib.cs_diag_move_value.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_longlong, ctypes.POINTER(ctypes.c_int),
                                   ctypes.POINTER(ctypes.c_longlong)]

ROWS = json.load(open(os.path.join(REPO,os.environ.get('POS','qcheck-positions.json'))))

def setup(k, hang=1, t=0):
    # 逐字照 best_move 的开关声明（r42 天梯 kwargs：tmfix/qsfix/nnue v2/rootfix）
    lib.cs_reset(); lib.cs_set_flags(1, 1, 0)
    eng._nnue_load_checked()
    lib.cs_set_nnue(1); lib.cs_set_nnue_inc(1); lib.cs_set_root_flags(1, 0)
    lib.cs_set_rep(0); lib.cs_set_qcheck(k, hang); lib.cs_set_qthreat(t)
    lib.cs_set_qcheck_bounds(QDMAX, EVMAX); lib.cs_set_threat_ext(EXT)

QDMAX,EVMAX,EXT=-1,0,0
eng = ev.Engine(nnue=True, nnue_v2=True, black_book=False, use_book=False)

def value(board, color, uci, depth, k, hang=1, t=0):
    setup(k, hang, t)
    mm = ev.uci_to_move(uci); out = ctypes.c_int(); nodes = ctypes.c_longlong()
    t0 = time.time()
    ab = lib.cs_diag_move_value(_encode(board), 0 if color == 'r' else 1,
                                mm[0]*90+mm[1], depth, 0,
                                ctypes.byref(out), ctypes.byref(nodes))
    return dict(score=out.value, nodes=nodes.value, aborted=ab,
                seconds=round(time.time()-t0, 3))

if __name__ == '__main__':
    depth = int(sys.argv[1]); ks = sys.argv[2].split(',')
    idxs = [int(x) for x in sys.argv[3:]] or list(range(len(ROWS)))
    outdir = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.environ.get('OUT','qcheck-out'))
    os.makedirs(outdir, exist_ok=True)
    for i in idxs:
        x = ROWS[i]
        board, _ = ev.parse_fen(x['fen'])
        color = 'r' if x['our_color'] == 'red' else 'b'
        f = os.path.join(outdir, f'{i}.json')
        r = json.load(open(f)) if os.path.exists(f) else {
            'i': i, 'game': x['game'], 'ply': x['ply'], 'played': x['played'],
            'best16': x['best16'], 'loss_cp16': x['loss_cp16'],
            'cp16_parent_stm': x['cp16_parent_stm'], 'depth': depth, 'v': {}}
        for ks_ in ks:
            # K 或 Knh（关悬空滤）
            hang = 0 if ks_.endswith('nh') else 1
            base = ks_.replace('nh', '')
            QDMAX,EVMAX,EXT=-1,0,0
            if base in ('a','ax'): k,t=2,0; QDMAX,EVMAX=2,3; EXT=2 if base=='ax' else 0
            elif base=='x': k,t=0,0; EXT=2
            elif base=='1x': k,t=1,0; EXT=2
            else: k, t = (int(base.split('t')[0]), int(base.split('t')[1])) if 't' in base else (int(base), 0)
            r['v'][ks_] = {role: value(list(board), color, x[mv], depth, k, hang, t)
                           for role, mv in (('played', 'played'), ('best16', 'best16'))}
        json.dump(r, open(f, 'w'), ensure_ascii=False)
        print(i, x['game'], {k: (v['played']['score'], v['best16']['score'],
                                 v['played']['nodes']+v['best16']['nodes'],
                                 round(v['played']['seconds']+v['best16']['seconds'],1))
                             for k, v in r['v'].items()}, flush=True)
