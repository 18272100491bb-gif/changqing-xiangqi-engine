#!/usr/bin/env python3
"""r44 重复罚分门回放:112局面 x 3臂(old/r42/capped),带实战seen历史,
实战原帽,书全关。用法 run_replay.py <shard> <total> [procs]"""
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
ARMS = {"old":0, "r42":1, "capped":2}
FP_POS = ["rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C5C1/9/RNBAKABNR w",
 "r1bakab1r/9/1cn4c1/p1p1p1p1p/9/9/P1P1P1P1P/1C2C4/9/RNBAKABNR w",
 "rnbakabnr/9/1c5c1/p1p1p1p1p/9/2P3P2/P3P3P/1C5C1/9/RNBAKABNR w"]
def fingerprint(mode):
    nodes=[]
    for fen in FP_POS:
        board,turn=ev.parse_fen(fen)
        kw=dict(KW); kw.update(depth=5,mate_scan=False,rep_split=mode)
        e=ev.Engine(**kw); e.best_move(board,turn)
        nodes.append(e.last_stats["nodes"])
    return nodes
def run_one(engines,pos,arm):
    e=engines[arm]
    e.fixed_caps=(pos["base_cap"],pos["ext_cap"])
    board,turn=ev.parse_fen(pos["fen"])
    legal=ev.legal_moves(board,turn)
    t0=time.time()
    mv,score=e.best_move(list(board),turn,seen=set(pos["seen"]))
    dt=time.time()-t0
    assert mv in legal,(pos["sid"],arm,mv)
    st=dict(e.last_stats)
    assert not st.get("book"),"book hit!"
    b=list(board); cap=b[mv[1]]; b[mv[1]]=b[mv[0]]; b[mv[0]]=None
    opp="b" if turn=="r" else "r"
    child=ev.to_fen(b,opp)
    return {"sid":pos["sid"],"group":pos["group"],"arm":arm,
      "move":ev.move_to_uci(mv),"child":child,"capture":cap,
      "child_in_seen":child in set(pos["seen"]),"score":score,
      "nodes":st["nodes"],"depth":st["completed_depth"],
      "extended":st.get("bank_extended"),"seconds":round(dt,2)}
def worker(shard,bini,items,sample,outdir):
    engines={a:ev.Engine(**dict(KW,rep_split=m)) for a,m in ARMS.items()}
    path=os.path.join(outdir,f"repgate-shard{shard}-bin{bini}.jsonl")
    with open(path,"w") as f:
        for j,(sid,arm) in enumerate(items):
            r=run_one(engines,sample[sid],arm)
            f.write(json.dumps(r)+"\n"); f.flush()
            print(f"shard{shard} bin{bini} {j+1}/{len(items)} {sid} {arm} "
                  f"{r['move']} nodes={r['nodes']} d={r['depth']} {r['seconds']}s",flush=True)
def main():
    shard,total=int(sys.argv[1]),int(sys.argv[2])
    procs=int(sys.argv[3]) if len(sys.argv)>3 else 4
    outdir=os.environ.get("OUT_DIR",f"out-{shard}"); os.makedirs(outdir,exist_ok=True)
    sample_list=json.load(open(os.path.join(HERE,"sample.json")))
    sample={p["sid"]:p for p in sample_list}
    fps={a:fingerprint(m) for a,m in ARMS.items()}
    print("fingerprints",fps,flush=True)
    for a,fp in fps.items():
        assert fp==[76623,34209,63115],f"fingerprint mismatch {a} {fp}"
    with open(os.path.join(outdir,"attest.txt"),"w") as f:
        f.write(f"shard {shard}/{total} fingerprints {fps}\nkwargs {json.dumps(KW,default=str)}\n")
    items=[(p["sid"],a) for p in sample_list for a in ARMS]
    # 按帽子排序后轮转分片/进程,负载大致均衡
    items.sort(key=lambda it:-sample[it[0]]["base_cap"])
    mine=items[shard::total]
    bins=[mine[i::procs] for i in range(procs)]
    def hb():
        t0=time.time()
        while True:
            time.sleep(60); print(f"heartbeat shard{shard} {time.time()-t0:.0f}s",flush=True)
    threading.Thread(target=hb,daemon=True).start()
    ps=[Process(target=worker,args=(shard,i,b,sample,outdir)) for i,b in enumerate(bins) if b]
    [p.start() for p in ps]; [p.join() for p in ps]
    bad=[p.exitcode for p in ps if p.exitcode]
    if bad: sys.exit(f"worker exit codes {bad}")
    print("done shard",shard,len(mine),flush=True)
if __name__=="__main__": main()
