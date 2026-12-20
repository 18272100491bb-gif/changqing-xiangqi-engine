#!/usr/bin/env python3
"""叶面剂量顶:口径逐字沿用 human-vs-self/train_hvs.py,只加两个臂。
H25=真人10万占比24.97%(旧x3+叶x1);JOIN15=真人10万+自对弈20858占比15.01%(旧x41+叶x6)。
两来源各一偏移,稠密归一化共用SELF那份。判据见 prereg.md。"""
import argparse, hashlib, json, math, os, time
import numpy as np
import torch, torch.nn as nn, torch.nn.functional as F
S=1120.0; BS=8192; EPOCHS=24
# 臂:(旧份数,叶面份数)
ARMS={'SELF':(10,3),'HUMAN':(10,3),'MIX':(10,3),'H100':(16,1),'H100D':(17,3),'H25':(3,1),'JOIN15':(41,6)}
AUXW=0.025
class Net(nn.Module):
 def __init__(self, seed, nsparse, ndense, aux):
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
  self.tsp=nn.EmbeddingBag(nsparse+1,1,mode='sum',padding_idx=nsparse)
  self.tdn=nn.Linear(ndense,1)
  nn.init.zeros_(self.tsp.weight); nn.init.zeros_(self.tdn.weight); nn.init.zeros_(self.tdn.bias)
  self.source_bias=nn.Parameter(torch.zeros(())); self.source_bias_hum=nn.Parameter(torch.zeros(()))
  self.aux=aux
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
  y=self.out(x).squeeze(1)+self.tsp(g(t['sp'])).squeeze(1)+self.tdn(g(t['dn'])).squeeze(1)
  if 'bs' in t: y=y+self.source_bias*g(t['bs'])+self.source_bias_hum*g(t['bh'])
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
 ap.add_argument('--data',default=os.path.join(os.path.dirname(os.path.abspath(__file__)),'slim1.npz'))
 ap.add_argument('--out',required=True); a=ap.parse_args()
 torch.set_num_threads(1); t0=time.time()
 z=np.load(a.data); D={k:z[k] for k in z.files}
 nold_c,nleaf_c=ARMS[a.arm]; auxw=AUXW; prod=0
 mu,sd=D['dn_mu'],D['dn_sd']
 nsparse=int(max(D[f'{s}__sparse'].max() for s in ('old','leaf','hum','humho','leafho','oldho','ext')))
 def tensors(n): return dict(fr=torch.tensor(D[f'{n}__fold_r'].astype(np.int64)),
  fb=torch.tensor(D[f'{n}__fold_b'].astype(np.int64)), side=torch.tensor(D[f'{n}__side'].astype(np.int64)),
  sp=torch.tensor(D[f'{n}__sparse'].astype(np.int64)),
  dn=torch.tensor(((D[f'{n}__dense']-mu)/sd).astype(np.float32)))
 def rows(n,idx):
  t=tensors(n); j=torch.tensor(idx); return {k:v[j] for k,v in t.items()},D[f'{n}__cp'][idx]
 def cat(parts):
  W=max(t['sp'].shape[1] for t in parts); out={}
  for k in parts[0]:
   xs=[]
   for t in parts:
    x=t[k]
    if k=='sp' and x.shape[1]<W: x=torch.cat([x,torch.full((len(x),W-x.shape[1]),nsparse,dtype=x.dtype)],1)
    xs.append(x)
   out[k]=torch.cat(xs)
  return out
 old=tensors('old'); n_old=len(old['side'])
 if a.arm=='SELF': leaf,leaf_cp=tensors('leaf'),D['leaf__cp']; src=np.zeros(len(leaf_cp))
 elif a.arm=='HUMAN': leaf,leaf_cp=rows('hum',D['hum20_idx']); src=np.ones(len(leaf_cp))
 elif a.arm in ('H100','H100D','H25'): leaf,leaf_cp=tensors('hum'),D['hum__cp']; src=np.ones(len(leaf_cp))
 elif a.arm=='JOIN15':
  t1,c1=tensors('hum'),D['hum__cp']; t2,c2=tensors('leaf'),D['leaf__cp']
  leaf=cat([t1,t2]); leaf_cp=np.concatenate([c1,c2]); src=np.concatenate([np.ones(len(c1)),np.zeros(len(c2))])
 else:
  t1,c1=rows('leaf',D['mix_self_idx']); t2,c2=rows('hum',D['mix_hum_idx'])
  leaf=cat([t1,t2]); leaf_cp=np.concatenate([c1,c2]); src=np.concatenate([np.zeros(len(c1)),np.ones(len(c2))])
  j=torch.tensor(D['mix_order']); leaf={k:v[j] for k,v in leaf.items()}; leaf_cp=leaf_cp[D['mix_order']]; src=src[D['mix_order']]
 n_leaf=len(leaf_cp)
 if a.arm=='H25': assert n_leaf==100000 and (src==1).sum()==100000
 if a.arm=='JOIN15': assert n_leaf==120858 and (src==1).sum()==100000 and (src==0).sum()==20858
 tr=cat([old,leaf])
 tr['bs']=torch.tensor(np.concatenate([np.zeros(n_old),(src==0).astype(float)]).astype(np.float32))
 tr['bh']=torch.tensor(np.concatenate([np.zeros(n_old),(src==1).astype(float)]).astype(np.float32))
 cp=np.concatenate([D['old__cp'],leaf_cp]); side=tr['side'].numpy()
 label_stm=np.where(side==0,2.8*np.clip(cp,-1500,1500),-2.8*np.clip(cp,-1500,1500))
 p=1/(1+np.exp(-label_stm/S))
 tgt=torch.tensor(p.astype(np.float32))
 aux_t=dict(cap=torch.tensor(D['aux_cap'].astype(np.float32)),chk=torch.tensor(D['aux_chk'].astype(np.float32)),
  typ=torch.tensor(D['aux_typ'].astype(np.int64)),gap=torch.tensor(D['aux_gap'].astype(np.float32)))
 steps_ep=20; total=steps_ep*EPOCHS; assert total==480
 idx=np.concatenate([np.arange(n_old)]*nold_c+[n_old+np.arange(n_leaf)]*nleaf_c)
 net=Net(a.seed,nsparse,D['old__dense'].shape[1],auxw>0)
 decay=[q for n_,q in net.named_parameters() if q.ndim>1 and not n_.startswith(('tsp','tdn','h_'))]
 nodecay=[q for n_,q in net.named_parameters() if q.ndim<=1 and n_ not in ('source_bias','source_bias_hum') and not n_.startswith(('tsp','tdn','h_'))]
 groups=[dict(params=decay,weight_decay=3e-5),dict(params=nodecay,weight_decay=0.0),
         dict(params=[net.source_bias,net.source_bias_hum],weight_decay=0.0,lr=1e-2),
         dict(params=[net.tsp.weight,net.tdn.weight],weight_decay=3e-4),
         dict(params=[net.tdn.bias],weight_decay=0.0)]
 heads=[q for n_,q in net.named_parameters() if n_.startswith('h_')]
 if heads: groups.append(dict(params=heads,weight_decay=0.0))
 opt=torch.optim.AdamW(groups,lr=2.5e-3)
 def lr_at(step):
  warm=steps_ep*2
  if step<warm: return step/max(warm,1)
  t=(step-warm)/max(total-warm,1); return 0.02+0.98*0.5*(1+math.cos(math.pi*t))
 sched=torch.optim.lr_scheduler.LambdaLR(opt,lr_at)
 rng=np.random.default_rng(a.seed+1); order=rng.permutation(idx); pos=0; hist=[]
 for step in range(total):
  batch=[]
  while len(batch)<BS:
   take=order[pos:pos+BS-len(batch)]; batch.extend(take.tolist()); pos+=len(take)
   if pos>=len(order): order=rng.permutation(idx); pos=0
  j=torch.tensor(batch)
  if auxw>0:
   y,aa=net(tr,j,aux=True); loss=((torch.sigmoid(y)-tgt[j])**2).mean()
   m=j<n_old; jj=j[m]
   al=(F.binary_cross_entropy_with_logits(aa[0][m],aux_t['cap'][jj])
      +F.binary_cross_entropy_with_logits(aa[1][m],aux_t['chk'][jj])
      +F.cross_entropy(aa[2][m],aux_t['typ'][jj])+F.mse_loss(aa[3][m],aux_t['gap'][jj]))
   if step%120==0 or step==total-1: hist.append([step,round(float(loss),6),round(float(al),4)])
   loss=loss+auxw*al
  else:
   loss=((torch.sigmoid(net(tr,j))-tgt[j])**2).mean()
   if step%120==0 or step==total-1: hist.append([step,round(float(loss),6),None])
  opt.zero_grad(); loss.backward(); nn.utils.clip_grad_norm_(net.parameters(),5.0); opt.step(); sched.step()
 preds={k:predict(net,tensors(k)) for k in ('ext','leafho','oldho','humho')}
 meta=dict(arm=a.arm,seed=a.seed,steps=total,auxw=auxw,prod=prod,n_old=n_old,n_leaf=n_leaf,
  nsparse=nsparse,pool=[nold_c,nleaf_c],leaf_share=float(nleaf_c*n_leaf/(nold_c*n_old+nleaf_c*n_leaf)),source_bias_points=float(net.source_bias)*S,source_bias_hum_points=float(net.source_bias_hum)*S,loss_hist=hist,
  dn_mu=mu.tolist(),dn_sd=sd.tolist(),torch=torch.__version__,
  data_sha256=hashlib.sha256(open(a.data,'rb').read()).hexdigest(),secs=round(time.time()-t0,1))
 os.makedirs(os.path.dirname(os.path.abspath(a.out)),exist_ok=True)
 weights={f'w_{k}':v.detach().numpy() for k,v in net.state_dict().items() if not k.startswith('h_')}
 np.savez(a.out,**preds,**weights,meta=np.array(json.dumps(meta)))
 print(json.dumps({k:meta[k] for k in ('arm','seed','steps','source_bias_points','loss_hist','secs')}),flush=True)
if __name__=='__main__': main()
