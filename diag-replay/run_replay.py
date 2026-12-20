#!/usr/bin/env python3
"""180 局中盘转折点回放:正招在咱根表 1x/16x/64x + 旧网1x。

引擎=天梯 combo 原样(engine/ 拷贝,只加 fixed_caps 定帽钩子,抄 replay592;
搜索 C 一字未动)。关书,孤立局面无重复历史(跟实战的差写进报告)。
臂:x1/x16/x64 = combo 网+威胁旁路,实战双帽同乘;old1 = 同搜索同帽只换
small-net2 并关威胁旁路(量新网+威胁旁路买到什么,不混将军排序)。
根表走 C 现成 trace(cs_set_trace):每层迭代每着 [着,分,精确标记,节点]。
坑:alpha-beta 下大半根着分只是界值,名次掺搜索顺序;半截迭代正招可能
没轮到。所以存全 trace,聚合分开报最后完整迭代/最后迭代+精确标记。
用法: run_replay.py <shard> (读 plan.json) 或 --timing N 本机量时。
"""
import json, os, sys, time, ctypes, threading
from multiprocessing import Process
HERE=os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE,'engine'))
import cengine as ev

KW=dict(depth=99,time_limit=None,tt_mode="flat",mate_scan=True,use_book=False,
    node_budget=6049792,tmfix=True,qsfix=True,lazyeval=False,rootfix=True,
    rootreserve=False,nnue=True,nnue_weights="combo-net.bin",nnue_incremental=True,
    nnue_v2=True,nnue_threat=True,node_bank=True,rep_split=2,bank_ext_fix=True,
    black_book=False,black_book_path=None,red_book=False,red_book_path=None,
    qcheck=1,qcheck_hang=1,qthreat=0,qcheck_qdmax=-1,qcheck_evmax=0,
    threat_ext=0,bank_debt_guard=True,check_order=True)
try:
    ev.Engine(**dict(KW,rules=True)); KW['rules']=True
except TypeError: pass
MULT={"x1":1,"x16":16,"x64":64,"old1":1}
FP=["rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C5C1/9/RNBAKABNR w",
 "r1bakab1r/9/1cn4c1/p1p1p1p1p/9/9/P1P1P1P1P/1C2C4/9/RNBAKABNR w"]

def fingerprint():
    out=[]
    for fen in FP:
        b,t=ev.parse_fen(fen); e=ev.Engine(**dict(KW,depth=5,mate_scan=False))
        e.best_move(b,t); out.append(e.last_stats["nodes"])
    return out

def make_engines():
    combo=ev.Engine(**KW)
    old=ev.Engine(**dict(KW,nnue_weights="small-net2.bin",nnue_threat=False))
    return combo,old

def run_one(engines,pos,arm):
    combo,old=engines; e=old if arm=="old1" else combo; k=MULT[arm]
    e.fixed_caps=(pos["base_cap"]*k,pos["ext_cap"]*k)
    lib=ev._load()
    if not hasattr(lib,'_trace_ready'):
        lib.cs_set_trace.argtypes=[ctypes.c_int]; lib.cs_trace_json.restype=ctypes.c_char_p
        lib._trace_ready=True
    board,turn=ev.parse_fen(pos["fen"])
    lib.cs_set_trace(1)
    t0=time.time(); mv,score=e.best_move(list(board),turn,seen=None); dt=time.time()-t0
    trace=json.loads(lib.cs_trace_json().decode()); lib.cs_set_trace(0)
    st=dict(e.last_stats)
    # 根表里正招/实走的名次:最后完整迭代 + 最后迭代
    def rank_of(it,uci):
        if not it: return None
        rows=sorted(it["moves"],key=lambda m:-m[1])
        for i,m in enumerate(rows):
            if ev.move_to_uci((m[0]//90,m[0]%90))==uci:
                return dict(rank=i+1,score=m[1],exact=m[2],nodes=m[3],
                            n_searched=len(rows),top=rows[0][1],d=it["d"],done=it["done"])
        return dict(rank=None,n_searched=len(rows),d=it["d"],done=it["done"])
    iters=trace.get("iters",[])
    complete=[i for i in iters if i["done"]]
    return dict(id=pos["id"],arm=arm,move=ev.move_to_uci(mv),score=score,
        nodes=st["nodes"],depth=st["completed_depth"],extended=st.get("bank_extended"),
        seconds=round(dt,2),salvaged=st.get("salvaged"),
        best16_last_complete=rank_of(complete[-1] if complete else None,pos["best16"]),
        best16_last=rank_of(iters[-1] if iters else None,pos["best16"]),
        played_last_complete=rank_of(complete[-1] if complete else None,pos["played"]),
        trace=trace)

def worker(shard,bini,items,positions,outdir):
    engines=make_engines()
    with open(os.path.join(outdir,f"replay-shard{shard}-bin{bini}.jsonl"),"w") as f:
        for j,(pid,arm) in enumerate(items):
            r=run_one(engines,positions[pid],arm)
            f.write(json.dumps(r)+"\n"); f.flush()
            print(f"s{shard}b{bini} {j+1}/{len(items)} {pid} {arm} {r['move']} "
                  f"n={r['nodes']} d={r['depth']} {r['seconds']}s",flush=True)

def main():
    positions={p["id"]:p for p in json.load(open(os.path.join(HERE,"positions.json")))}
    if sys.argv[1]=="--timing":
        n=int(sys.argv[2]); engines=make_engines()
        print("fingerprint",fingerprint(),flush=True)
        ids=sorted(positions)[::max(1,len(positions)//n)][:n]
        for pid in ids:
            for arm in ("x1","old1"):
                r=run_one(engines,positions[pid],arm)
                print(pid,arm,r["move"],"played",positions[pid]["played"],
                      "best16",positions[pid]["best16"],r["nodes"],r["depth"],
                      f"{r['seconds']}s",r["best16_last_complete"],flush=True)
        return
    shard=int(sys.argv[1]); outdir=os.environ.get("OUT_DIR",f"out-{shard}")
    os.makedirs(outdir,exist_ok=True)
    plan=json.load(open(os.path.join(HERE,"plan.json")))
    open(os.path.join(outdir,"attest.txt"),"w").write(
        f"shard {shard}\nfingerprint {fingerprint()}\nkwargs {json.dumps(KW,default=str)}\n")
    def hb():
        t0=time.time()
        while True: time.sleep(60); print(f"heartbeat {time.time()-t0:.0f}s",flush=True)
    threading.Thread(target=hb,daemon=True).start()
    bins=plan["shards"][str(shard)]["bins"]
    ps=[Process(target=worker,args=(shard,i,it,positions,outdir)) for i,it in enumerate(bins)]
    [p.start() for p in ps]; [p.join() for p in ps]
    bad=[p.exitcode for p in ps if p.exitcode]
    if bad: sys.exit(f"worker exit codes {bad}")
if __name__=="__main__": main()
