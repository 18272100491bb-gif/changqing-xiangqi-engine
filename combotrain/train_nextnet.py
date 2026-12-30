#!/usr/bin/env python3
"""下一版网：现役候选网 CNBALL 配方只加 CNB 自对弈训练边 x2。
真人对照仍 x5.5；自对弈有自己的来源偏移，不跟 hum 混。归一化、网络、
优化器、检查点选择都沿用 train_contrast.py，步数只随新池子大小自然变化。
固定八种子、种子 7 出候选，不看考卷挑种子。"""
import argparse, hashlib, json, math, os, time, copy
import numpy as np
from pool_spec import build_pool, stats
import torch, torch.nn as nn, torch.nn.functional as F
S=1120.0; BS=8192; AUXW=float(os.environ.get('AUXW','0.025'))
class Net(nn.Module):
 def __init__(self, seed, nsparse, ndense, threat, aux):
  super().__init__(); self.pad=700; acc=128
  self.ft=nn.EmbeddingBag(self.pad+1,acc,mode='sum',padding_idx=self.pad)
  self.ft_bias=nn.Parameter(torch.zeros(acc))
  self.l1=nn.Linear(2*acc,32); self.l2=nn.Linear(32,32); self.out=nn.Linear(32,1)
  g=torch.Generator().manual_seed(seed)
  nn.init.normal_(self.ft.weight,0,0.05,generator=g)
  with torch.no_grad(): self.ft.weight[self.pad].zero_()
  g2=torch.Generator().manual_seed(seed+1000003)
  for layer,std in ((self.l1,0.08),(self.l2,0.12),(self.out,0.10)):
   nn.init.normal_(layer.weight,0,std,generator=g2); nn.init.zeros_(layer.bias)
  self.threat=threat
  if threat:
   self.tsp=nn.EmbeddingBag(nsparse+1,1,mode='sum',padding_idx=nsparse)
   self.tdn=nn.Linear(ndense,1)
   nn.init.zeros_(self.tsp.weight); nn.init.zeros_(self.tdn.weight); nn.init.zeros_(self.tdn.bias)
  self.source_bias=nn.Parameter(torch.zeros(())); self.source_bias_hum=nn.Parameter(torch.zeros(())); self.source_bias_sp=nn.Parameter(torch.zeros(()))
  if aux:
   self.h_cap=nn.Linear(256,1); self.h_chk=nn.Linear(256,1)
   self.h_typ=nn.Linear(256,8); self.h_gap=nn.Linear(256,1)
   for h in (self.h_cap,self.h_chk,self.h_typ,self.h_gap): nn.init.zeros_(h.weight); nn.init.zeros_(h.bias)
 def forward(self,t,j=None,aux=False):
  g=(lambda x: x if j is None else x[j])
  fr,fb,side=g(t['fr']),g(t['fb']),g(t['side'])
  ar,ab=self.ft(fr)+self.ft_bias, self.ft(fb)+self.ft_bias
  m=(side==0).unsqueeze(1)
  h=torch.cat([torch.where(m,ar,ab),torch.where(m,ab,ar)],1).clamp(0,1)
  x=self.l2(self.l1(h).clamp(0,1)).clamp(0,1)
  y=self.out(x).squeeze(1)
  if self.threat: y=y+self.tsp(g(t['sp'])).squeeze(1)+self.tdn(g(t['dn'])).squeeze(1)
  if 'leaf' in t: y=y+self.source_bias*g(t['leaf'])+self.source_bias_hum*g(t['hum'])+self.source_bias_sp*g(t['spflag'])
  if aux: return y,(self.h_cap(h).squeeze(1),self.h_chk(h).squeeze(1),self.h_typ(h),self.h_gap(h).squeeze(1))
  return y
@torch.no_grad()
def predict(net,t):
 net.eval(); out=[]
 for i in range(0,len(t['side']),16384):
  j=torch.arange(i,min(i+16384,len(t['side'])))
  raw=net(t,j).numpy(); out.append(np.where(t['side'][j].numpy()==0,S*raw,-S*raw))
 return np.concatenate(out)
def main():
 ap=argparse.ArgumentParser(); ap.add_argument('--arm',required=True); ap.add_argument('--seed',type=int,required=True)
 ap.add_argument('--data',required=True); ap.add_argument('--out',required=True)
 ap.add_argument('--auxw',type=float,default=AUXW); a=ap.parse_args()
 torch.set_num_threads(2); t0=time.time()
 z=np.load(a.data); D={k:z[k] for k in z.files}
 assert a.arm=='NEXTSP'; combo=True; auxw=a.auxw
 _C=np.load(os.path.join(os.path.dirname(os.path.abspath(__file__)),'cnb-features.npz'))
 for _k in _C.files: D[_k]=_C[_k]
 _S=np.load(os.path.join(os.path.dirname(os.path.abspath(__file__)),'selfplay-features.npz'))
 for _k in _S.files: D[_k]=_S[_k]
 for _n in ('cnb','cnbho','sp','spho'): D[f'{_n}__dense']=D[f'{_n}__dense54']
 # 攻势30维接在威胁24稠密后面;安慰剂同宽噪声(tempo列两臂都留真恒1,其余29列噪声)
 # 噪声按(种子,数据集)定种子生成,考卷噪声跟训练噪声独立
 _X=np.load(os.path.join(os.path.dirname(os.path.abspath(__file__)),'initiative-X.npz'))
 for _n in ('train','fork','leaf','hum','val','ext','leafho','oldho','humho'):
  _x=_X[f'{_n}__X'].astype(np.float32)
  assert len(_x)==len(D[f'{_n}__side']), _n
  D[f'{_n}__dense']=np.hstack([D[f'{_n}__dense'],_x]).astype(np.float32)
 dn_all=np.vstack([D['train__dense'],D['fork__dense'],D['leaf__dense'],D['hum__dense']]); mu,sd=dn_all.mean(0),dn_all.std(0)+1e-6; mu[24+28]=0.0; sd[24+28]=1.0  # tempo恒1不标准化
 NS=177
 def tensors(n): return dict(fr=torch.tensor(D[f'{n}__fold_r'].astype(np.int64)),
  fb=torch.tensor(D[f'{n}__fold_b'].astype(np.int64)), side=torch.tensor(D[f'{n}__side'].astype(np.int64)),
  sp=torch.tensor(D[f'{n}__sparse'].astype(np.int64)),
  dn=torch.tensor(((D[f'{n}__dense']-mu)/sd).astype(np.float32)))
 parts=['train','fork','leaf','hum','cnb','sp']
 Ts=[tensors(n) for n in parts]; ns=[len(t['side']) for t in Ts]
 W=max(t['sp'].shape[1] for t in Ts)
 tr={}
 for k in Ts[0]:
  xs=[]
  for t in Ts:
   x=t[k]
   if k=='sp' and x.shape[1]<W: x=torch.cat([x,torch.full((len(x),W-x.shape[1]),NS,dtype=x.dtype)],1)
   xs.append(x)
  tr[k]=torch.cat(xs)
 leaf_flag=np.zeros(sum(ns),np.float32); leaf_flag[ns[0]+ns[1]:ns[0]+ns[1]+ns[2]]=1
 hum_flag=np.zeros(sum(ns),np.float32); hum_flag[ns[0]+ns[1]+ns[2]:sum(ns[:5])]=1
 sp_flag=np.zeros(sum(ns),np.float32); sp_flag[sum(ns[:5]):]=1
 tr['leaf']=torch.tensor(leaf_flag); tr['hum']=torch.tensor(hum_flag); tr['spflag']=torch.tensor(sp_flag)
 cp=np.concatenate([D[f'{n}__cp'] for n in parts]); side=tr['side'].numpy()
 label_stm=np.where(side==0,2.8*np.clip(cp,-1500,1500),-2.8*np.clip(cp,-1500,1500))
 p=1/(1+np.exp(-label_stm/S))
 result=np.concatenate([D['train__result'],np.full(sum(ns)-ns[0],np.nan)])
 res_stm=np.where(side==0,result,1-result)
 p=np.where(np.isnan(result),p,0.7*p+0.3*res_stm)
 tgt=torch.tensor(p.astype(np.float32))
 wrow=np.ones(sum(ns),np.float32); wrow[ns[0]:ns[0]+ns[1]]=4.0
 # A方案(数据构成配平,设计文档composition-fix-design.md):按(块,黑走,stm<=-150)查weights-a.json保留系数降权,其余配方逐字不动
 _wa=json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'weights-a.json')))
 _stm=np.where(side==0,cp,-cp); _ret=np.ones(sum(ns),np.float32); _off=0
 for _i,_n in enumerate(parts):
  _m=(side[_off:_off+ns[_i]]==1)&(_stm[_off:_off+ns[_i]]<=-150); _ret[_off:_off+ns[_i]][_m]=_wa['f'][_n]; _off+=ns[_i]
 wrow=torch.tensor(wrow*_ret)
 auxrow=np.full(sum(ns),-1,np.int64); auxrow[:ns[0]]=D['train__auxrow']; auxrow=torch.tensor(auxrow)
 aux_t=dict(cap=torch.tensor(D['aux_cap'].astype(np.float32)),chk=torch.tensor(D['aux_chk'].astype(np.float32)),
  typ=torch.tensor(D['aux_typ'].astype(np.int64)),gap=torch.tensor(D['aux_gap'].astype(np.float32)))
 pool,half=build_pool(D['self__layer'],D['hum__layer']); pstats=stats(pool,half)
 assert math.ceil(len(pool)/BS)==540 and abs(pstats['leaf_share']-0.15029)<1e-4, pstats
 # CNB 新增池:ALL=x5.5(半份按角色分层定种子);QUIET=只安静行重复到新增行数逐行相等
 _roles=D['cnb__role']; _rng=np.random.default_rng(20261221); _halves=[]
 for _r in ('capture_leaf','pika_leaf','quiet'):
  _ix=np.where(_roles==_r)[0]; _halves.append(_rng.choice(_ix,len(_ix)//2,replace=False))
 _all=np.concatenate([np.arange(len(_roles))]*5+_halves)
 _add=_all
 _sp=np.concatenate([np.arange(ns[5])]*2)
 pool=np.concatenate([pool,_add+sum(ns[:4]),_sp+sum(ns[:5])])
 pstats=dict(pstats,cnb_added_rows=int(len(_add)),selfplay_rows=int(ns[5]),
  selfplay_added_rows=int(len(_sp)),selfplay_dose=2.0,pool_rows_total=int(len(pool)))
 _pb=_ret[pool]; _ps=side[pool]; _pt=_stm[pool]; _bm=_ps==1
 _share=float(_pb[_bm&(_pt<=-150)].sum()/_pb[_bm].sum())
 print(f'OPTION-A composition check: black stm<=-150 weighted share={_share:.4f} (target 0.3312)',flush=True)
 assert abs(_share-0.3312)<0.003, _share
 total=math.ceil(len(pool)/BS)
 net=Net(a.seed,NS,54,combo,auxw>0)
 decay=[q for n_,q in net.named_parameters() if q.ndim>1 and not n_.startswith(('tsp','tdn','h_'))]
 nodecay=[q for n_,q in net.named_parameters() if q.ndim<=1 and n_ not in ('source_bias','source_bias_hum','source_bias_sp') and not n_.startswith(('tsp','tdn','h_'))]
 groups=[dict(params=decay,weight_decay=3e-5),dict(params=nodecay,weight_decay=0.0),
         dict(params=[net.source_bias,net.source_bias_hum,net.source_bias_sp],weight_decay=0.0,lr=1e-2)]
 if combo:
  groups.append(dict(params=[net.tsp.weight,net.tdn.weight],weight_decay=3e-4))
  groups.append(dict(params=[net.tdn.bias],weight_decay=0.0))
 heads=[q for n_,q in net.named_parameters() if n_.startswith('h_')]
 if heads: groups.append(dict(params=heads,weight_decay=0.0))
 opt=torch.optim.AdamW(groups,lr=2.5e-3)
 steps_ep=total//8
 def lr_at(step):
  warm=steps_ep*2
  if step<warm: return step/max(warm,1)
  t=(step-warm)/max(total-warm,1); return 0.02+0.98*0.5*(1+math.cos(math.pi*t))
 sched=torch.optim.lr_scheduler.LambdaLR(opt,lr_at)
 # val
 va=tensors('val'); vcp=D['val__cp']; vside=va['side'].numpy()
 vlab=np.where(vside==0,2.8*np.clip(vcp,-1500,1500),-2.8*np.clip(vcp,-1500,1500))
 vp=1/(1+np.exp(-vlab/S)); vres=D['val__result']; vrs=np.where(vside==0,vres,1-vres)
 vp=np.where(np.isnan(vres),vp,0.7*vp+0.3*vrs); vtgt=torch.tensor(vp.astype(np.float32))
 @torch.no_grad()
 def val_loss():
  net.eval(); ls=[]
  for i in range(0,len(vtgt),16384):
   j=torch.arange(i,min(i+16384,len(vtgt))); ls.append(((torch.sigmoid(net(va,j))-vtgt[j])**2).numpy())
  net.train(); return float(np.concatenate(ls).mean())
 rng=np.random.default_rng(a.seed+1); order=rng.permutation(pool)
 hist=[]; best=(1e9,None,-1)
 for step in range(total):
  j=torch.tensor(order[step*BS:(step+1)*BS])
  if auxw>0:
   y,aa=net(tr,j,aux=True)
   loss=(wrow[j]*(torch.sigmoid(y)-tgt[j])**2).sum()/wrow[j].sum()
   ar=auxrow[j]; m=ar>=0
   if m.any():
    jj=ar[m]
    al=(F.binary_cross_entropy_with_logits(aa[0][m],aux_t['cap'][jj])
       +F.binary_cross_entropy_with_logits(aa[1][m],aux_t['chk'][jj])
       +F.cross_entropy(aa[2][m],aux_t['typ'][jj])+F.mse_loss(aa[3][m],aux_t['gap'][jj]))
    loss=loss+auxw*al
  else:
   loss=(wrow[j]*(torch.sigmoid(net(tr,j))-tgt[j])**2).sum()/wrow[j].sum()
  opt.zero_grad(); loss.backward(); nn.utils.clip_grad_norm_(net.parameters(),5.0); opt.step(); sched.step()
  if (step+1)%steps_ep==0 or step==total-1:
   vl=val_loss(); hist.append([step+1,round(vl,6),round(float(net.source_bias)*S,1)])
   if vl<best[0]: best=(vl,{k:v.detach().clone() for k,v in net.state_dict().items()},step+1)
 final={k:v.detach().clone() for k,v in net.state_dict().items()}
 net.load_state_dict(best[1])
 preds={k:predict(net,tensors(k)) for k in ('ext','leafho','oldho','humho','cnbho','spho')}
 meta=dict(arm=a.arm,seed=a.seed,steps=total,option_a_weights=_wa['f'],option_a_black_band_share=_share,auxw=auxw,ns=dict(zip(parts,ns)),
  leaf_frac=pstats['leaf_share'],pool=pstats,source_bias_hum_points=float(net.source_bias_hum)*S,source_bias_sp_points=float(net.source_bias_sp)*S,best_step=best[2],best_val=best[0],
  val_hist=hist,source_bias_points=float(net.source_bias)*S,nsparse=NS,
  dn_mu=mu.tolist(),dn_sd=sd.tolist(),torch=torch.__version__,
  data_sha256=hashlib.sha256(open(a.data,'rb').read()).hexdigest(),secs=round(time.time()-t0,1))
 os.makedirs(os.path.dirname(os.path.abspath(a.out)),exist_ok=True)
 weights={f'w_{k}':v.numpy() for k,v in best[1].items() if not k.startswith('h_')}
 weights.update({f'fin_{k}':v.numpy() for k,v in final.items() if not k.startswith('h_')})
 np.savez(a.out,**preds,**weights,meta=np.array(json.dumps(meta)))
 print(json.dumps({k:meta[k] for k in ('arm','seed','steps','best_step','best_val','val_hist','source_bias_points','secs')}),flush=True)
if __name__=='__main__': main()
