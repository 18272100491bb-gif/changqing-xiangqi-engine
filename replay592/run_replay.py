#!/usr/bin/env python3
"""r44 replay592 单片回放:plan.json 给本片的 bin(每 bin 一个进程),
每项 (局面id, 臂) 孤立清表、定帽、关书搜索一次,逐项打印耗时并落 jsonl。
臂:x1a/x1b/x4/x16/x64 = 实战普通帽与延长帽同乘倍数;strat1 = 1倍帽+策略开关。"""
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
MULT = {"x1a":1,"x1b":1,"x4":4,"x16":16,"x64":64,"strat1":1}
FP_POS = ["rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C5C1/9/RNBAKABNR w",
 "r1bakab1r/9/1cn4c1/p1p1p1p1p/9/9/P1P1P1P1P/1C2C4/9/RNBAKABNR w",
 "rnbakabnr/9/1c5c1/p1p1p1p1p/9/2P3P2/P3P3P/1C5C1/9/RNBAKABNR w"]

def fingerprint(strat=False):
    nodes=[]
    for fen in FP_POS:
        board,turn=ev.parse_fen(fen)
        kw=dict(KW); kw.update(depth=5,mate_scan=False,strat=strat)
        e=ev.Engine(**kw); e.best_move(board,turn)
        nodes.append(e.last_stats["nodes"])
    return nodes

def run_one(engines,pos,arm):
    k=MULT[arm]
    e=engines[arm=="strat1"]
    e.fixed_caps=(pos["base_cap"]*k,pos["ext_cap"]*k)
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
      "extended":st.get("bank_extended"),"base_cap":st.get("bank_base_cap"),
      "ext_cap":st.get("bank_ext_cap"),"strat_ctr":st.get("strat_ctr"),
      "tt_size":st.get("tt_size"),"salvaged":st.get("salvaged"),
      "root_pv":st.get("root_pv"),"seconds":round(dt,2)}

def worker(shard,bini,items,positions,outdir):
    engines={False:ev.Engine(**KW),True:ev.Engine(**dict(KW,strat=True))}
    path=os.path.join(outdir,f"replay-shard{shard}-bin{bini}.jsonl")
    with open(path,"w") as f:
        for j,(pid,arm) in enumerate(items):
            r=run_one(engines,positions[pid],arm)
            f.write(json.dumps(r)+"\n"); f.flush()
            print(f"shard{shard} bin{bini} {j+1}/{len(items)} {pid} {arm} "
                  f"{r['move']} nodes={r['nodes']} d={r['depth']} {r['seconds']}s",
                  flush=True)

def main():
    shard=int(sys.argv[1])
    outdir=os.environ.get("OUT_DIR",f"out-{shard}"); os.makedirs(outdir,exist_ok=True)
    plan=json.load(open(os.path.join(HERE,"plan.json")))
    positions={p["id"]:p for p in json.load(open(os.path.join(HERE,"positions.json")))}
    fp=fingerprint(False); fps=fingerprint(True)
    print("fingerprint",fp,"strat",fps,flush=True)
    assert fp==[76623,34209,63115],f"fingerprint mismatch {fp}: not the ladder engine"
    with open(os.path.join(outdir,"attest.txt"),"w") as f:
        f.write(f"shard {shard} pool {plan['shards'][str(shard)]['pool']} "
                f"wave {plan['shards'][str(shard)]['wave']}\n"
                f"fingerprint {fp} strat_fingerprint {fps}\nkwargs {json.dumps(KW,default=str)}\n")
    def hb():
        t0=time.time()
        while True:
            time.sleep(60); print(f"heartbeat shard{shard} {time.time()-t0:.0f}s",flush=True)
    threading.Thread(target=hb,daemon=True).start()
    bins=plan["shards"][str(shard)]["bins"]
    ps=[Process(target=worker,args=(shard,i,items,positions,outdir))
        for i,items in enumerate(bins)]
    [p.start() for p in ps]; [p.join() for p in ps]
    bad=[p.exitcode for p in ps if p.exitcode]
    if bad: sys.exit(f"worker exit codes {bad}")
    print("done shard",shard,flush=True)
if __name__=="__main__": main()
