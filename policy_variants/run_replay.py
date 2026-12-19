#!/usr/bin/env python3
"""r44 policy-variants 单片回放:配置逐字照 replay592(天梯41b2587,书全关,定帽),
臂=基线+五个策略模式(见 csearch.c g_strat 注释),全是1倍实战原帽。"""
import json, os, sys, threading, time
from multiprocessing import Process
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import cengine as ev
KW = dict(depth=99, time_limit=None, tt_mode="flat", mate_scan=True,
          use_book=False, node_budget=6049792, tmfix=True, qsfix=True,
          lazyeval=False, rootfix=True, rootreserve=False,
          nnue=True, nnue_weights="small-net2.bin", nnue_incremental=True,
          nnue_v2=True, rep_split=False, node_bank=True, bank_ext_fix=True,
          black_book=False, black_book_path=None,
          red_book=False, red_book_path="red-book-full.json",
          qcheck=1, qcheck_hang=1, qthreat=0, qcheck_qdmax=-1,
          qcheck_evmax=0, threat_ext=0, bank_debt_guard=False)
MODE = {"base":0,"full":1,"leaf":2,"lmr":3,"hangkeep":4,"hard":5}
FP_POS = ["rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C5C1/9/RNBAKABNR w",
 "r1bakab1r/9/1cn4c1/p1p1p1p1p/9/9/P1P1P1P1P/1C2C4/9/RNBAKABNR w",
 "rnbakabnr/9/1c5c1/p1p1p1p1p/9/2P3P2/P3P3P/1C5C1/9/RNBAKABNR w"]
def fingerprint(mode=0):
    nodes=[]
    for fen in FP_POS:
        board,turn=ev.parse_fen(fen)
        kw=dict(KW); kw.update(depth=5,mate_scan=False,strat=mode)
        e=ev.Engine(**kw); e.best_move(board,turn)
        nodes.append(e.last_stats["nodes"])
    return nodes
def run_one(engines,pos,arm):
    e=engines[MODE[arm]]
    e.fixed_caps=(pos["base_cap"],pos["ext_cap"])
    board,turn=ev.parse_fen(pos["fen"])
    legal=ev.legal_moves(board,turn)
    t0=time.time()
    mv,score=e.best_move(list(board),turn,seen=None)
    dt=time.time()-t0
    assert mv in legal,(pos["id"],arm,mv)
    st=dict(e.last_stats)
    assert not st.get("book"),"book hit in replay!"
    b=list(board); cap=b[mv[1]]; b[mv[1]]=b[mv[0]]; b[mv[0]]=None
    opp="b" if turn=="r" else "r"
    return {"id":pos["id"],"arm":arm,"move":ev.move_to_uci(mv),
      "child":ev.to_fen(b,opp),"capture":cap,"score":score,
      "nodes":st["nodes"],"depth":st["completed_depth"],
      "extended":st.get("bank_extended"),"strat_ctr":st.get("strat_ctr"),
      "seconds":round(dt,2)}
def worker(shard,bini,items,positions,outdir):
    engines={m:ev.Engine(**dict(KW,strat=m)) for m in range(6)}
    path=os.path.join(outdir,f"replay-shard{shard}-bin{bini}.jsonl")
    with open(path,"w") as f:
        for j,(pid,arm) in enumerate(items):
            r=run_one(engines,positions[pid],arm)
            f.write(json.dumps(r)+"\n"); f.flush()
            if j%10==0 or j+1==len(items):
                print(f"shard{shard} bin{bini} {j+1}/{len(items)} {pid} {arm} {r['seconds']}s",flush=True)
def main():
    shard=int(sys.argv[1])
    outdir=os.environ.get("OUT_DIR",f"out-{shard}"); os.makedirs(outdir,exist_ok=True)
    plan=json.load(open(os.path.join(HERE,"plan.json")))
    positions={p["id"]:p for p in json.load(open(os.path.join(HERE,"positions.json")))}
    fps={a:fingerprint(m) for a,m in MODE.items()}
    print("fingerprints",fps,flush=True)
    assert fps["base"]==[76623,34209,63115],f"fingerprint mismatch {fps['base']}"
    with open(os.path.join(outdir,"attest.txt"),"w") as f:
        f.write(f"shard {shard} pool {plan['shards'][str(shard)]['pool']}\nfingerprints {fps}\nkwargs {json.dumps(KW,default=str)}\n")
    def hb():
        t0=time.time()
        while True:
            time.sleep(60); print(f"heartbeat shard{shard} {time.time()-t0:.0f}s",flush=True)
    threading.Thread(target=hb,daemon=True).start()
    bins=plan["shards"][str(shard)]["bins"]
    ps=[Process(target=worker,args=(shard,i,items,positions,outdir)) for i,items in enumerate(bins)]
    [p.start() for p in ps]; [p.join() for p in ps]
    bad=[p.exitcode for p in ps if p.exitcode]
    if bad: sys.exit(f"worker exit codes {bad}")
    print("done shard",shard,flush=True)
if __name__=="__main__": main()
