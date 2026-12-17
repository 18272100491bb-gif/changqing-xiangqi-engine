#!/usr/bin/env python3
"""天梯 100 局行为验身（preflight，指纹之外的第二道门）。

指纹协议关 mate_scan，rootfix 开/关指纹同为 [85393, 37806, 108504]，
分不开开关——这道门直接测行为，沿用根层配对赛 preflight_root_r41.py
（fix/r41-root 8a10111）的两个已知缺陷局面：清单口径（rootfix 开）必须
走 PV，同口径关掉 rootfix 必须照旧送车。任何一格不对非零退出，不许开赛。
节点预算口径确定性，换机器结果不变。
"""
import json, os, sys
import cengine

BASE = os.path.dirname(os.path.abspath(__file__))
CASES = [
    # game 459 黑 ply34：PV g3e2，旧默认送车 f1e1
    ("1CRakab1c/9/8c/p1p6/4p1p2/2P6/P3P1n2/2N1B4/4Ar3/4KABN1 b",
     "f1e1", "g3e2"),
    # game 452 红 ply39：PV b8b1，旧默认送车 b8e8
    ("1nbak2r1/1R2aR3/4b4/3rp1p1p/p1PN5/9/P3P3P/3CC4/Nc2K4/2cA1AB2 w",
     "b8e8", "b8b1"),
]
MANIFEST = json.load(open(os.path.join(
    BASE, os.environ.get('MANIFEST', 'match_manifest_ladder_r41.json'))))
KW = MANIFEST["arms"]["ROOTFIX"]["kwargs"]
assert KW["rootfix"] is True and KW["rootreserve"] is False, KW
ok = True
for label, kw, want_i in (("ROOTFIX(清单口径)", KW, 2),
                          ("关开关对照", dict(KW, rootfix=False), 1)):
    for case in CASES:
        fen, want = case[0], case[want_i]
        eng = cengine.Engine(**kw)
        board, turn = cengine.parse_fen(fen)
        mv, score = eng.best_move(board[:], turn, max_nodes=6049792)
        got = cengine.move_to_uci(mv)
        st = eng.last_stats
        print(f"BEHAVIOR {label} {fen[:20]}... got={got} want={want} "
              f"pv={st.get('root_pv')} source={st.get('root_source')} "
              f"nodes={st.get('nodes')} depth={st.get('completed_depth')}",
              flush=True)
        if got != want:
            print(f"BEHAVIOR FAIL: {label} 走 {got}，应走 {want}。拒赛。",
                  flush=True)
            ok = False
print("BEHAVIOR OK" if ok else "BEHAVIOR FAILED", flush=True)
sys.exit(0 if ok else 6)
