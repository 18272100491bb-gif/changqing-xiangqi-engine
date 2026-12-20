#!/usr/bin/env python3
"""幻影将帅单独量测:180坏手+592对照 x base/fix/placebo(+3%双帽)。
当前默认引擎(join15网+威胁+将军排序,关书,无重复历史),实战双帽 x1。
fix=real_king1;placebo=同搜索只把帽放大3%(保守安慰剂:白给算力)。
选招子局面 FEN 一起落盘,第二波深度16标注算净cp。"""
import json,os,sys,time,threading
from multiprocessing import Process
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,os.path.join(HERE,'engine'))
import cengine as ev
KW=dict(depth=99,time_limit=None,use_book=False,black_book=False,red_book=False)
FP=["rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C5C1/9/RNBAKABNR w",
 "r1bakab1r/9/1cn4c1/p1p1p1p1p/9/9/P1P1P1P1P/1C2C4/9/RNBAKABNR w"]
def fingerprint():
 out=[]
 for fen in FP:
  b,t=ev.parse_fen(fen); e=ev.Engine(**dict(KW,depth=6,node_budget=0,real_king=0))
  mv,sc=e.best_move(list(b),t); out.append([ev.move_to_uci(mv),sc,e.last_stats["nodes"]])
 return out
def child_fen(fen,uci):
 b,t=ev.parse_fen(fen); mv=ev.uci_to_move(uci)
 b=list(b); b[mv[1]]=b[mv[0]]; b[mv[0]]=None
 return ev.to_fen(b,'b' if t=='r' else 'r')
def run_one(engines,pos,arm):
 e=engines[arm]; k=1.03 if arm=="placebo" else 1.0
 e.fixed_caps=(int(pos["base_cap"]*k),int(pos["ext_cap"]*k))
 b,t=ev.parse_fen(pos["fen"]); t0=time.time()
 mv,score=e.best_move(list(b),t,seen=None); dt=time.time()-t0
 u=ev.move_to_uci(mv)
 return dict(id=pos["id"],set=pos["set"],arm=arm,move=u,score=score,
  nodes=e.last_stats["nodes"],depth=e.last_stats["completed_depth"],
  extended=e.last_stats.get("bank_extended"),seconds=round(dt,2),
  child_fen=child_fen(pos["fen"],u))
def worker(shard,bini,items,positions,outdir):
 engines={a:ev.Engine(**dict(KW,real_king=1 if a=="fix" else 0)) for a in ("base","fix","placebo")}
 with open(os.path.join(outdir,f"replay-shard{shard}-bin{bini}.jsonl"),"w") as f:
  for j,(pid,arm) in enumerate(items):
   r=run_one(engines,positions[pid],arm)
   f.write(json.dumps(r)+"\n"); f.flush()
   print(f"s{shard}b{bini} {j+1}/{len(items)} {pid} {arm} {r['move']} n={r['nodes']} d={r['depth']} {r['seconds']}s",flush=True)
def main():
 positions={p["id"]:p for p in json.load(open(os.path.join(HERE,"positions.json")))}
 if sys.argv[1]=="--smoke":
  print("fingerprint",fingerprint(),flush=True)
  engines={a:ev.Engine(**dict(KW,real_king=1 if a=="fix" else 0)) for a in ("base","fix","placebo")}
  p=list(positions.values())[0]
  for a in engines: print(a,run_one(engines,p,a),flush=True)
  return
 shard=int(sys.argv[1]); outdir=os.environ.get("OUT_DIR",f"out-{shard}"); os.makedirs(outdir,exist_ok=True)
 plan=json.load(open(os.path.join(HERE,"plan.json")))
 fp=fingerprint()
 assert fp==[["h0g2",147,598445],["h0g2",620,411658]], f"指纹不对 {fp}"
 open(os.path.join(outdir,"attest.txt"),"w").write(f"shard {shard}\nfingerprint {fp}\n")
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
