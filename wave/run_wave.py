#!/usr/bin/env python3
"""搜索消融通用跑器。plan.json 定死臂(kwargs)和任务;定深任务引擎按臂复用(TT每手清),
定帽任务每任务新引擎+fixed_caps,银行不跨局面串。关书、无历史。"""
import json,os,sys,time,threading
from multiprocessing import Process
HERE=os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0,os.path.join(HERE,'engine')); os.chdir(os.path.join(HERE,'engine'))
import cengine as ev
BASE=dict(time_limit=None,use_book=False,red_book=False,black_book=False)
def worker(shard,bini,items,arms,outdir):
    engines={}
    with open(os.path.join(outdir,f"wave-shard{shard}-bin{bini}.jsonl"),"w") as f:
        for j,t in enumerate(items):
            kw=dict(BASE,**arms[t['arm']])
            if t['mode']=='depth':
                key=(t['arm'],t['depth'])
                if key not in engines: engines[key]=ev.Engine(depth=t['depth'],node_budget=0,**kw)
                e=engines[key]; e.fixed_caps=None
            else:
                e=ev.Engine(depth=99,node_budget=t['caps'][0],**kw); e.fixed_caps=tuple(t['caps'])
            b,turn=ev.parse_fen(t['fen']); t0=time.time()
            mv,score=e.best_move(list(b),turn,seen=None)
            st=e.last_stats
            r=dict(set=t['set'],id=t['id'],arm=t['arm'],move=ev.move_to_uci(mv) if mv else None,
              score=score,nodes=st.get('nodes'),depth=st.get('completed_depth'),
              extended=st.get('bank_extended'),pc=st.get('prune_counters'),
              ms=int((time.time()-t0)*1000))
            f.write(json.dumps(r)+"\n"); f.flush()
            if j%20==0: print(f"s{shard}b{bini} {j+1}/{len(items)} {t['set']} {t['arm']} n={r['nodes']} d={r['depth']}",flush=True)
def main():
    shard=int(sys.argv[1]); outdir=os.path.abspath(os.environ.get("OUT_DIR",f"out-{shard}"))
    os.makedirs(outdir,exist_ok=True)
    plan=json.load(open(os.path.join(HERE,"plan.json")))
    # 指纹:开关全关定深5两局面
    fp=[]
    for fen in ["rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C5C1/9/RNBAKABNR w",
                "r1bakab1r/9/1cn4c1/p1p1p1p1p/9/9/P1P1P1P1P/1C2C4/9/RNBAKABNR w"]:
        b,t=ev.parse_fen(fen); e=ev.Engine(depth=5,node_budget=0,**BASE)
        mv,sc=e.best_move(b,t); fp.append([ev.move_to_uci(mv),sc,e.last_stats['nodes']])
    open(os.path.join(outdir,"attest.txt"),"w").write(f"shard {shard}\nfingerprint {fp}\narms {json.dumps(plan['arms'])}\n")
    print("fingerprint",fp,flush=True)
    def hb():
        t0=time.time()
        while True: time.sleep(60); print(f"heartbeat {time.time()-t0:.0f}s",flush=True)
    threading.Thread(target=hb,daemon=True).start()
    bins=plan["shards"][str(shard)]["bins"]
    ps=[Process(target=worker,args=(shard,i,it,plan['arms'],outdir)) for i,it in enumerate(bins) if it]
    [p.start() for p in ps]; [p.join() for p in ps]
    bad=[p.exitcode for p in ps if p.exitcode]
    if bad: sys.exit(f"worker exit codes {bad}")
if __name__=="__main__": main()
