#!/usr/bin/env python3
"""r44 TT校准单片:大TT(16倍2^24/64倍2^25)重跑 + 实战难棋1倍小表遥测。
配置照抄 replay592 (关书/定帽/条件预留原样),只改表大小;逐项落TT计数器。"""
import json,os,sys,threading,time,ctypes,resource
from multiprocessing import Process
BASE=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); HERE=os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0,BASE); sys.path.insert(0,os.path.join(BASE,'replay592'))
import cengine as ev
from run_replay import KW,fingerprint

def run_one(e,lib,t):
    lib.cs_set_tt_bits(t['bits'])
    e.fixed_caps=(t['base_cap']*t['mult'],t['ext_cap']*t['mult'])
    board,turn=ev.parse_fen(t['fen']); legal=ev.legal_moves(board,turn)
    t0=time.time(); mv,score=e.best_move(list(board),turn,seen=None); dt=time.time()-t0
    assert mv in legal,(t['key'],mv)
    st=dict(e.last_stats); assert not st.get('book')
    c=(ctypes.c_longlong*6)(); lib.cs_tt_counters(c)
    b=list(board); cap=b[mv[1]]; b[mv[1]]=b[mv[0]]; b[mv[0]]=None
    opp='b' if turn=='r' else 'r'
    return dict(key=t['key'],group=t['group'],id=t['id'],arm=t['arm'],bits=t['bits'],
      tt_slots=1<<t['bits'],move=ev.move_to_uci(mv),child=ev.to_fen(b,opp),capture=cap,
      score=score,nodes=st['nodes'],depth=st['completed_depth'],
      extended=st.get('bank_extended'),base_cap=st.get('bank_base_cap'),ext_cap=st.get('bank_ext_cap'),
      tt_size=st.get('tt_size'),tt_ctr=list(c),salvaged=st.get('salvaged'),
      root_pv=st.get('root_pv'),seconds=round(dt,2),
      rss_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024))

def worker(shard,bini,keys,tasks,outdir):
    e=ev.Engine(**KW); lib=e._lib
    path=os.path.join(outdir,f'tt-shard{shard}-bin{bini}.jsonl')
    with open(path,'w') as f:
        for j,k in enumerate(keys):
            r=run_one(e,lib,tasks[k])
            f.write(json.dumps(r)+'\n'); f.flush()
            print(f"shard{shard} bin{bini} {j+1}/{len(keys)} {k} {r['move']} n={r['nodes']} d={r['depth']} tt={r['tt_size']} {r['seconds']}s",flush=True)

def main():
    shard=int(sys.argv[1]); outdir=os.environ.get('OUT_DIR',f'out-{shard}'); os.makedirs(outdir,exist_ok=True)
    plan=json.load(open(os.path.join(HERE,'plan.json')))
    tasks={t['key']:t for t in json.load(open(os.path.join(HERE,'tasks.json')))}
    lib=ev.Engine(**KW)._lib
    lib.cs_set_tt_bits(19); fp=fingerprint(False)
    lib.cs_set_tt_bits(25); fpb=fingerprint(False)
    print('fingerprint19',fp,'fingerprint25',fpb,flush=True)
    assert fp==[76623,34209,63115],f'fp mismatch {fp}'
    with open(os.path.join(outdir,'attest.txt'),'w') as f:
        f.write(f"shard {shard} pool {plan['shards'][str(shard)]['pool']} wave {plan['shards'][str(shard)]['wave']}\n"
                f"fingerprint19 {fp} fingerprint25 {fpb}\nmemtotal {open('/proc/meminfo').readline().strip()}\n")
    def hb():
        t0=time.time()
        while True: time.sleep(60); print(f'heartbeat shard{shard} {time.time()-t0:.0f}s',flush=True)
    threading.Thread(target=hb,daemon=True).start()
    bins=plan['shards'][str(shard)]['bins']
    ps=[Process(target=worker,args=(shard,i,ks,tasks,outdir)) for i,ks in enumerate(bins) if ks]
    [p.start() for p in ps]; [p.join() for p in ps]
    bad=[p.exitcode for p in ps if p.exitcode]
    if bad: sys.exit(f'worker exit codes {bad}')
    print('done shard',shard,flush=True)
if __name__=='__main__': main()
