#!/usr/bin/env python3
import sys,json,os,time,ctypes,pathlib,collections
R=os.path.dirname(os.path.abspath(__file__))+'/..'; REPO=os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0,REPO)
def prep():
    import cengine as ev
    lab={}
    for i in range(20): lab.update(json.load(open(f'{R}/round43/netv3/label-out/labels-shard{i}.json')))
    def cp(l,clip=1500):
        return (1500 if l['mate_stm']>0 else -1500) if l['mate_stm'] else (l['cp_stm'] or 0)
    # games exact as prep_items
    LB=pathlib.Path(f'{R}/round42/ladder'); files={}
    for f in sorted((LB/'out').rglob('gl42-COMBO42-*-game-*.json'),key=lambda x:(0 if 'gitlab' in x.parts else 1 if 'circleci' in x.parts else 2,str(x))):
        try:g=json.load(open(f))
        except:continue
        files.setdefault((g['our_color'],g['game_index']),g)
    am=json.load(open(LB/'amendment.json'));sch=json.load(open(LB/'repo/r42_ladder_schedule.json'))['shards']
    kept=[s for s in sch if s['pool']!='gitlab' or s['shard']//2 in am['keep_pairs']]
    want={(s['color'],i) for s in kept for i in s['idxs']}
    games={f"{k[0]}{k[1]}":g for k,g in files.items() if k in want}
    lm=json.load(open(f'{R}/round43/netv3/loss-moves.json')); rows=[]
    counts=collections.Counter()
    for x in lm:
        g=games[x['game']]; entry=g['log'][x['ply']]
        assert entry['move']==x['played'],(x,entry)
        cap=entry.get('capture'); p=lab[f"16|{x['fen']}"];c=lab[f"16|{x['played_child']}"]
        loss=cp(p)-(-cp(c)); mate=abs((entry.get('telemetry') or {}).get('score') or 0)>90000
        counts['cap' if cap else 'quiet']+=1
        if loss>=100:counts['capbad' if cap else 'quietbad']+=1
        if cap and loss>=100 and not mate:
            rows.append({**x,'capture':cap,'piece':entry.get('piece'),'loss_cp16':loss,'cp16_parent_stm':cp(p),'cp16_child_stm':cp(c),'best16':p['bestmove'],'pv16':p.get('pv'),'telemetry':entry.get('telemetry'),'moves_prefix':g['moves'][:x['ply']],'kwargs':g['arm_report']['kwargs']})
        if cap and loss<=30 and not mate:counts['control']+=1
    print(counts,'rows',len(rows),'games',len({x['game'] for x in rows}))
    json.dump(rows,open(f'{REPO}/root-greed-positions.json','w'),ensure_ascii=False)
    return rows

def one(x):
    import cengine as ev
    from cengine import _load,_encode
    lib=_load()
    lib.cs_set_trace.argtypes=[ctypes.c_int];lib.cs_trace_json.restype=ctypes.c_char_p
    lib.cs_diag_move_value_warm.restype=ctypes.c_int
    lib.cs_diag_move_value_warm.argtypes=[ctypes.c_char_p,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_longlong,ctypes.POINTER(ctypes.c_int),ctypes.POINTER(ctypes.c_longlong)]
    # seen reconstruction
    board,turn=ev.parse_fen(ev.START_FEN);seen=set()
    # parse_fen return check handled below if turn weird
    moves=x['moves_prefix']
    for i in range(len(moves)+1):
        turn='r' if i%2==0 else 'b'; seen.add(ev.to_fen(board,turn))
        if i<len(moves):
            m=ev.uci_to_move(moves[i]);board[m[1]]=board[m[0]];board[m[0]]=None
    color='r' if x['our_color']=='red' else 'b'
    assert ev.to_fen(board,color)==x['fen'],(ev.to_fen(board,color),x['fen'])
    eng=ev.Engine(**x['kwargs']);tele=x['telemetry']
    eng._bank=tele['bank_after']+tele['nodes']-x['kwargs']['node_budget']
    lib.cs_set_trace(1);t0=time.time();mv,score=eng.best_move(list(board),color,seen=seen);t_full=time.time()-t0
    trace=json.loads(lib.cs_trace_json().decode());lib.cs_set_trace(0)
    stats=dict(eng.last_stats)
    done=[it for it in trace['iters'] if it['done']]; last=done[-1]; D=last['d']
    def uci(m):return ev.move_to_uci((m//90,m%90))
    table=[]
    for m,v,exact,nodes in last['moves']:
        u=uci(m);mm=ev.uci_to_move(u)
        table.append(dict(move=u,score=v,exact=bool(exact),nodes_cum=nodes,capture=board[mm[1]],piece=board[mm[0]]))
    table_sorted=sorted(table,key=lambda z:-z['score'])
    for i,z in enumerate(table_sorted):z['rank']=i+1
    quiet=[z for z in table_sorted if not z['capture']]
    targets=[]
    for role,u in [('played',x['played']),('best_quiet',quiet[0]['move'] if quiet else None),('best16',x['best16'])]:
        if u and u not in [t[1] for t in targets]:targets.append((role,u))
        elif u:
            # record alias later by move
            pass
    exacts={};timings={}
    for depth in ((D,D+1,D+2) if trace['iters'] and not trace['iters'][-1]['done'] else (D,D+1)):
        for role,u in targets:
            mm=ev.uci_to_move(u);move=mm[0]*90+mm[1];out=ctypes.c_int();nodes=ctypes.c_longlong()
            t0=time.time();ab=lib.cs_diag_move_value_warm(_encode(board),0 if color=='r' else 1,move,depth,0,ctypes.byref(out),ctypes.byref(nodes));dt=time.time()-t0
            exacts.setdefault(u,{})[str(depth)]=dict(score=out.value,nodes=nodes.value,aborted=ab,seconds=round(dt,3))
            timings[f'{role}@{depth}']=round(dt,3)
    return {**{k:x[k] for k in ('game','our_color','opening','ply','fen','played','capture','piece','loss_cp16','cp16_parent_stm','best16','telemetry')},
      'replay_move':ev.move_to_uci(mv) if mv else None,'replay_score':score,'replay_stats':stats,'seconds_full':round(t_full,3),
      'completed_full_depth':D,'trace_iters':[dict(d=it['d'],done=it['done'],n=len(it['moves']),start=it['start'],end=it['end']) for it in trace['iters']],
      'final_partial':trace['iters'][-1] if trace['iters'] and not trace['iters'][-1]['done'] else None,
      'root_table':table_sorted,'best_quiet':quiet[0]['move'] if quiet else None,'exact':exacts,'timings':timings,
      'seconds_total':round(t_full+sum(timings.values()),3)}
if __name__=='__main__':
    if sys.argv[1]=='prep':prep()
    elif sys.argv[1]=='one':
        rows=json.load(open(f'{REPO}/root-greed-positions.json'));i=int(sys.argv[2]);t0=time.time();r=one(rows[i]);r['wall']=round(time.time()-t0,3)
        os.makedirs(f'{REPO}/root-greed-out',exist_ok=True);json.dump(r,open(f'{REPO}/root-greed-out/{i}.json','w'),ensure_ascii=False)
        print(i,r['game'],r['ply'],'full',r['seconds_full'],'total',r['seconds_total'],'D',r['completed_full_depth'],'replay',r['replay_move'],r['replay_score'],r['replay_stats'].get('nodes'),'orig',r['played'],r['telemetry'],'timings',r['timings'],'exact',r['exact'],flush=True)
