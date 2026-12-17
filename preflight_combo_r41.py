#!/usr/bin/env python3
"""r41 组合验证(FIX+网络 vs FIX)行为验身,指纹之外的第二道门。

指纹协议关 mate_scan,rootfix 开关在指纹上完全看不见(拼分支时实测:
FIX [85393,37806,108504]、NN [96838,46858,68364],跟开关关着逐值
相同),所以这道门直接测行为,三组全是拼分支当天本机实测后冻结的:

A. 根层开关真活着(手写评估,game459 黑 / game452 红,节点预算
   6,049,792 确定性口径):开关关必须送车,开关开必须改走 PV。
   只测"开"不够——关着也走对的话,这局面就分不开开关了。
B. 网络+修复接线(同两局,NN 臂):冻结实测着法与 root_source=1
   (复核中止、只认精确候选)。网络评估不同,459 不要求走手写臂的
   PV,只要求走它自己的 PV 且来源合法。
C. 饱和区同分带(网络分 ±3455 咱分天花板附近,ref-vectors 极端
   局面):定深 6/7 逼复核真成功(source 2/3),冻结着法/来源/带宽。
   实测结论是带宽 13 在网络尺度上依然很窄——赢定局面同分带多半
   只有 1 手,威胁次级键基本没机会说了算;唯一带=2 的一格加深后
   选的仍是精确分最高那手。-3455 那局是威胁否决把 PV 挡掉、池里
   没精确候选的 source=4,修复版回 PV(f2e1),旧语义走 e0e1。
   任何一格漂移都说明引擎不是登记的那个,拒赛。

节点/定深口径确定性,换机器结果不变。固定时间口径下复核成功率随
机器漂移,不拿来验身——赛内遥测记 root_source/band,赛后审计。
"""
import sys
import cengine as ev

COMMON = dict(depth=99, time_limit=None, tt_mode='flat', mate_scan=True,
              use_book=True, node_budget=6049792, tmfix=True, qsfix=True,
              lazyeval=False, rootreserve=False)
NN = dict(nnue=True, nnue_weights='small-net1.bin', nnue_incremental=True)
ok = True

def check(label, fen, kw, want_mv, want=None, max_nodes=6049792):
    global ok
    e = ev.Engine(**kw); b, t = ev.parse_fen(fen)
    mv, sc = e.best_move(b[:], t, max_nodes=max_nodes)
    got = ev.move_to_uci(mv); st = e.last_stats
    row = {k: st.get(k) for k in ('root_pv', 'root_source', 'root_band',
                                  'root_eligible', 'completed_depth')}
    print(f"BEHAVIOR {label} got={got} want={want_mv} score={sc} {row}",
          flush=True)
    if got != want_mv:
        print(f"BEHAVIOR FAIL {label}: 走 {got},应走 {want_mv}。拒赛。")
        ok = False
    for k, v in (want or {}).items():
        if st.get(k) != v:
            print(f"BEHAVIOR FAIL {label}: {k}={st.get(k)},应为 {v}。拒赛。")
            ok = False

# A: game459 黑 ply34 / game452 红 ply39
CASES = [("g459", "1CRakab1c/9/8c/p1p6/4p1p2/2P6/P3P1n2/2N1B4/4Ar3/4KABN1 b",
          "f1e1", "g3e2", "i7i0"),
         ("g452", "1nbak2r1/1R2aR3/4b4/3rp1p1p/p1PN5/9/P3P3P/3CC4/Nc2K4/2cA1AB2 w",
          "b8e8", "b8b1", "b8b1")]
for name, fen, blunder, pv, nn_mv in CASES:
    check(f"{name} OFF", fen, dict(COMMON, rootfix=False), blunder,
          {'root_source': 0})
    check(f"{name} FIX", fen, dict(COMMON, rootfix=True), pv,
          {'root_source': 1, 'root_band': 1, 'root_pv': pv})
    # B: 网络臂走自己的 PV,复核中止时带里只剩精确候选
    check(f"{name} NN+FIX", fen, dict(COMMON, rootfix=True, **NN), nn_mv,
          {'root_source': 1, 'root_band': 1, 'root_pv': nn_mv})

# C: (fen, depth, 着法, source, band) —— 网络静态分见注释
SAT = [
    # -1987(黑行棋,赢定):唯一带=2 的一格,加深成功(source3)
    ("4ka3/4a4/1n2b4/p1p4Pp/5r3/2P1p4/P7P/2N1B4/4A4/4KAB2 b", 6, "f5f6", 3, 2),
    ("4ka3/4a4/1n2b4/p1p4Pp/5r3/2P1p4/P7P/2N1B4/4A4/4KAB2 b", 7, "f5f6", 3, 1),
    # -2191 / +1581 / +1735 / +1348:复核全成功,带仍只有 1 手
    ("2bak4/4a4/4b1n2/2p6/4P3p/2Pc5/2p5P/B3BA1Cc/3K5/3A5 w", 7, "d1e1", 3, 1),
    ("2bakab2/9/3R5/4C4/P1P1P4/8p/r8/4B4/9/3AKA3 w", 7, "d7e7", 2, 1),
    ("2bakabn1/4rC1R1/n8/p1p1N1p1p/9/2P6/Pr2P1P1P/5C3/9/R1BAKAB2 w", 7, "f2e2", 2, 1),
    ("2b1kab2/4a4/5n3/9/P4P3/8R/9/4B4/4A4/2BAK4 b", 7, "f7h6", 2, 1),
    # -3455 饱和正中心:威胁否决挡 PV、池里没精确候选 -> 回 PV
    ("3a1k3/3r5/4b4/8p/4p4/p7p/9/5A2c/1n7/1c2KA3 w", 7, "f2e1", 4, 0),
    # 起始局面:正常尺度对照格
    ("rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C5C1/9/RNBAKABNR w", 6, "h0g2", 2, 1),
]
for i, (fen, d, mv, src, band) in enumerate(SAT):
    kw = dict(COMMON, rootfix=True, use_book=False, node_budget=0, depth=d, **NN)
    check(f"sat{i} d{d}", fen, kw, mv,
          {'root_source': src, 'root_band': band}, max_nodes=0)

print("COMBO PREFLIGHT OK" if ok else "COMBO PREFLIGHT FAILED", flush=True)
sys.exit(0 if ok else 6)
