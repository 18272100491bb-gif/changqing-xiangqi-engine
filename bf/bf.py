#!/usr/bin/env python3
"""r44 执黑短板 wave1: 片0-7诊断(皮卡鱼2000自打+天梯局面参考分曲线), 片8-39黑库扩库。
扩库照 r43_book/redbook 流水线: 限强对手实走探路(这回2000档钉120k节点=天梯口径,
旧黑库是1800 movetime探的), 出书局面满血皮卡鱼 d16 MultiPV8 定着, 15cp内优先咱引擎
自己那手, 迭代5轮堵路, max-ply 22。咱引擎=锁定配置(join15+搜索+see_mode3), 书全关。"""
import json, os, subprocess, sys, time, pathlib
from multiprocessing import Pool
R = pathlib.Path(__file__).resolve().parent; REPO = R.parent
sys.path.insert(0, str(R/'engine'))
import engine_v516r as E
OTHER = {'r':'b','b':'r'}
OPENINGS = ['h2e2','b2e2','g3g4','c3c4']
CFG = dict(real_king=1, futility=True, fut_d1=True, fut_d2=True, fut_margin1=250,
  fut_margin2=450, fut_lmp1=-1, fut_lmp2=-1, fut_nonpv=True, fut_ex_pressure=0,
  fut_ex_killer=True, lmr2=True, lmr_min_depth=3, lmr_min_index=3, lmr_base_milli=750,
  lmr_div_milli=2500, lmr_hist1=2000, lmr_hist2=12000, see_mode=3)
def kwargs(**over):
    k = dict(depth=99, time_limit=None, tt_mode='flat', mate_scan=True, use_book=False,
        node_budget=6049792, tmfix=True, qsfix=True, lazyeval=False, rootfix=True,
        rootreserve=False, nnue=True, nnue_weights='join15-net.bin', nnue_incremental=True,
        nnue_v2=True, node_bank=True, rep_split=2, bank_ext_fix=True, black_book=False,
        red_book=False, qcheck=1, qcheck_hang=1, qthreat=0, qcheck_qdmax=-1, qcheck_evmax=0,
        threat_ext=0, bank_debt_guard=True, rules=True, nnue_threat=True, check_order=True, **CFG)
    k.update(over); return k

class UCI:
    def __init__(self, opts):
        p = REPO/'pika-elo'/'pikafish'
        self.p = subprocess.Popen([str(p)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            text=True, bufsize=1, cwd=str(p.parent))
        self.send('uci'); self.wait('uciok')
        for k,v in opts.items(): self.send(f'setoption name {k} value {v}')
        self.send('isready'); self.wait('readyok')
    def send(self,s): self.p.stdin.write(s+'\n'); self.p.stdin.flush()
    def wait(self,t):
        L=[]
        while True:
            l=self.p.stdout.readline()
            if not l: raise RuntimeError('uci died')
            L.append(l.strip())
            if t in l: return L
    def new(self): self.send('ucinewgame'); self.send('isready'); self.wait('readyok')
    def go(self, pos, cmd):
        self.send(pos); self.send(cmd); return self.wait('bestmove')
    def elo_move(self, moves):
        return self.go('position startpos moves '+' '.join(moves), 'go nodes 120000')[-1].split()[1]
    def best_fen(self, fen, depth):
        self.new()
        lines = self.go(f'position fen {fen} - - 0 1', f'go depth {depth}'); cp=None
        for l in lines:
            a=l.split()
            if len(a)>8 and a[0]=='info' and 'score' in a and 'pv' in a:
                j=a.index('score')
                cp = int(a[j+2]) if a[j+1]=='cp' else (10000-abs(int(a[j+2]))*10)*(1 if int(a[j+2])>0 else -1)
        return (lines[-1].split()[1] if len(lines[-1].split())>1 else None), cp
    def multipv(self, fen, depth=16):
        self.new(); out={}
        for l in self.go(f'position fen {fen} - - 0 1', f'go depth {depth}'):
            a=l.split()
            if len(a)>10 and a[0]=='info' and 'multipv' in a and 'pv' in a and 'score' in a:
                j=a.index('score'); k=a.index('pv')
                if a[j+1]!='cp': continue
                out[int(a[a.index('multipv')+1])] = (a[k+1], int(a[j+2]))
        return [out[k] for k in sorted(out)]

def elo_uci(): return UCI({'Threads':1,'Hash':128,'UCI_LimitStrength':'true','UCI_Elo':2000})
def full_uci(mpv=False):
    o={'Threads':1,'Hash':128}
    if mpv: o['MultiPV']=8
    return UCI(o)
def apply_b(b,u):
    f,t=E.uci_to_move(u); b[t]=b[f]; b[f]=None; return b
def board_after(moves):
    b,_=E.parse_fen(E.START_FEN)
    for u in moves: apply_b(b,u)
    return b

# ---------- 诊断 ----------
def diag_worker(tasks):
    import adjudication as adj
    red, black, full = elo_uci(), elo_uci(), full_uci()
    games=[]
    for opening, gi in tasks['games']:
        red.new(); black.new(); moves=[opening]
        positions=[E.to_fen(board_after([]),'r'), E.to_fen(board_after(moves),'b')]
        result, reason = 'draw','步数上限'
        while True:
            turn='r' if len(moves)%2==0 else 'b'; b=board_after(moves)
            if not E.legal_moves(b,turn):
                result='black_win' if turn=='r' else 'red_win'; reason='绝杀' if E.in_check(b,turn) else '困毙'; break
            v=adj.repetition_verdict(positions,moves)
            if v:
                result='draw' if v['verdict']=='draw' else ('black_win' if v['verdict']=='red_loss' else 'red_win')
                reason=v['reason']; break
            if adj.insufficient_material(b): result,reason='draw','子力不足'; break
            if len(moves)>=240: break
            u=(red if turn=='r' else black).elo_move(moves)
            if E.uci_to_move(u) not in E.legal_moves(b,turn):
                result='black_win' if turn=='r' else 'red_win'; reason=f'非法 {u}'; break
            moves.append(u); positions.append(E.to_fen(board_after(moves),OTHER[turn]))
        games.append(dict(opening=opening,gi=gi,result=result,reason=reason,moves=moves))
        print('self',opening,gi,result,len(moves),flush=True)
    curve=[]
    for c in tasks['curve']:
        b=board_after(c['moves']); turn='r' if len(c['moves'])%2==0 else 'b'
        fen=E.to_fen(b,turn); mv,cp=full.best_fen(fen,16)
        curve.append({k:c[k] for k in ('color','idx','opening','ply','result','nbook','lastbook')} |
                     dict(fen=fen,turn=turn,cp_turn=cp,best=mv))
    return games, curve

# ---------- 扩库 ----------
_BOOK={}; _opp=_pika=_eng=None
def init_sim(book):
    global _BOOK,_opp; _BOOK=book; _opp=elo_uci()
def simulate(task):
    opening, idx = task; side='b'; max_ply=22
    _opp.new(); moves=[opening]; b=board_after(moves); hits=0
    while True:
        turn='r' if len(moves)%2==0 else 'b'
        if len(moves)>=max_ply:
            return dict(opening=opening,moves=moves,book_moves=hits,exit_ply=len(moves)+1,exit_reason='max_ply')
        if turn==side:
            fen=E.to_fen(b,side); u=_BOOK.get(fen)
            if u is None or E.uci_to_move(u) not in E.legal_moves(b,side):
                return dict(opening=opening,moves=moves,book_moves=hits,exit_ply=len(moves)+1,
                            exit_reason='out_of_book' if u is None else 'illegal',exit_fen=fen)
            hits+=1
        else:
            if not E.legal_moves(b,turn):
                return dict(opening=opening,moves=moves,book_moves=hits,exit_ply=len(moves)+1,exit_reason='opp_no_moves')
            u=_opp.elo_move(moves)
        moves.append(u); apply_b(b,u)
def init_eval():
    global _pika,_eng
    _pika=full_uci(mpv=True)
    import cengine; _eng=cengine.Engine(**kwargs()); _eng._mod=cengine
def eval_node(node):
    cands=_pika.multipv(node['fen'],16)
    if not cands: return None
    _eng._bank=0; b,_=E.parse_fen(node['fen'])
    m,s=_eng.best_move(list(b),'b',max_nodes=1200000)
    eng=_eng._mod.move_to_uci(m) if m else None
    best=cands[0][1]; chosen,src=cands[0],'pika_best'
    for c in cands:
        if c[0]==eng and best-c[1]<=15:
            chosen,src=c,('pika_best' if c is cands[0] else 'engine_compat'); break
    return {**node,'book_move':chosen[0],'cp_black':chosen[1],'best_cp':best,'source':src,
            'engine_move_build':eng,'cands':[list(c) for c in cands]}

def main():
    shard=int(sys.argv[1]); workers=int(sys.argv[2]) if len(sys.argv)>2 else 4
    out=REPO/f'out-{shard}'; out.mkdir(exist_ok=True); t0=time.time()
    if shard<8:
        # 200局自打(四首着各50) + 曲线1916局面, 8片分
        games=[(OPENINGS[i%4],i) for i in range(200)]
        curve=json.load(open(R/'curve.json'))
        g=[x for i,x in enumerate(games) if i%8==shard]
        c=[x for i,x in enumerate(curve) if i%8==shard]
        chunks=[dict(games=g[i::workers],curve=c[i::workers]) for i in range(workers)]
        with Pool(workers) as p: res=p.map(diag_worker,chunks)
        json.dump(dict(games=[x for a,_ in res for x in a],curve=[x for _,b in res for x in b],
                       seconds=round(time.time()-t0)),open(out/f'diag-{shard}.json','w'),ensure_ascii=False)
        print('diag done',shard,len(g),len(c),round(time.time()-t0)); return
    g=shard-8
    # 32组: c3c4/b2e2 各10组(分最低/库最浅), h2e2/g3g4 各6组
    groups=['c3c4']*10+['b2e2']*10+['h2e2']*6+['g3g4']*6
    opening=groups[g]
    book=dict(json.load(open(REPO/'black-book-v2.json'))['moves'])
    new=[]; stats=[]
    for it in range(5):
        with Pool(workers,initializer=init_sim,initargs=(book,)) as p:
            sims=p.map(simulate,[(opening,i) for i in range(120)])
        exits={}
        for s in sims:
            if s['exit_reason']=='out_of_book':
                e=exits.setdefault(s['exit_fen'],dict(fen=s['exit_fen'],opening=opening,ply=s['exit_ply'],
                    moves=s['moves'],n_seen=0,side='b',group=g,iter=it))
                e['n_seen']+=1
        stats.append(dict(iter=it,book_moves=sum(s['book_moves'] for s in sims)/len(sims),
            max_ply=sum(1 for s in sims if s['exit_reason']=='max_ply'),exits=len(exits),
            exit_ply=sum(s['exit_ply'] for s in sims)/len(sims)))
        print(g,opening,stats[-1],round(time.time()-t0),flush=True)
        if not exits: break
        with Pool(workers,initializer=init_eval) as p:
            nodes=[x for x in p.map(eval_node,list(exits.values())) if x]
        for n in nodes: book[n['fen']]=n['book_move']
        new+=nodes
    # 扩完再探一次覆盖(同组内, 乐观口径, 合并后另探)
    json.dump(dict(group=g,opening=opening,new=new,stats=stats,seconds=round(time.time()-t0)),
              open(out/f'expand-{shard}.json','w'),ensure_ascii=False)
    print('expand done',g,opening,len(new),round(time.time()-t0))
if __name__=='__main__': main()
