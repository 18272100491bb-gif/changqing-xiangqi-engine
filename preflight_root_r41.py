#!/usr/bin/env python3
"""r41 根层修复配对赛行为验身（preflight，指纹之外的第二道门）。

指纹协议关 mate_scan，三臂节点指纹必然相同，分不开臂。这道门直接
测行为：两个已知缺陷局面（诊断报告 game 459 黑 / game 452 红）全
预算跑三臂——现行臂必须走送车着，最小修与份额臂必须改走 PV。
任何一格不对就非零退出，不许开赛。节点预算口径确定性，换机器
结果不变（审计轮 21,583 次调用逐值复现坐实）。"""
import json, sys
import cengine

CASES = [
    # game 459 黑 ply34：PV g3e2（皮卡鱼正招，威胁1），送车 f1e1（威胁0）
    ("1CRakab1c/9/8c/p1p6/4p1p2/2P6/P3P1n2/2N1B4/4Ar3/4KABN1 b",
     "f1e1", "g3e2"),
    # game 452 红 ply39：PV b8b1（皮卡鱼正招，威胁1），送车 b8e8（威胁0）
    ("1nbak2r1/1R2aR3/4b4/3rp1p1p/p1PN5/9/P3P3P/3CC4/Nc2K4/2cA1AB2 w",
     "b8e8", "b8b1"),
]
MANIFEST = json.load(open("match_manifest_r41_root.json"))
ok = True
for arm in ("CTRL", "FIX", "RES"):
    kw = MANIFEST["arms"][arm]["kwargs"]
    for fen, blunder, pv in CASES:
        eng = cengine.Engine(**kw)
        board, turn = cengine.parse_fen(fen)
        mv, score = eng.best_move(board[:], turn, max_nodes=6049792)
        got = cengine.move_to_uci(mv)
        want = blunder if arm == "CTRL" else pv
        st = eng.last_stats
        print(f"BEHAVIOR {arm} {fen[:20]}... got={got} want={want} "
              f"pv={st.get('root_pv')} source={st.get('root_source')} "
              f"nodes={st.get('nodes')} depth={st.get('completed_depth')}",
              flush=True)
        if got != want:
            print(f"BEHAVIOR FAIL: {arm} 走 {got}，应走 {want}。拒赛。",
                  flush=True)
            ok = False
sys.exit(0 if ok else 6)
