#!/usr/bin/env python3
"""合体线训练:折叠700+威胁旁路+来源偏移(+可选引擎辅助题,仅旧行)。
stage1臂 BASE/A010/A025/A050 = SM03T逐字(eyes-clean train_ec)只加辅助头;
LIT = 同教材换生产目标0.7/0.3。辅助头零初始化,开训时各臂逐位相同。判据见 prereg.md。"""
import argparse, hashlib, json, math, os, time
import numpy as np
import torch, torch.nn as nn, torch.nn.functional as F
S=1120.0; BS=8192; EPOCHS=24
ARMS={'BASE':(0.0,0),'A010':(0.01,0),'A025':(0.025,0),'A050':(0.05,0),'LIT':(0.0,1)}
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
  self.source_bias=nn.Parameter(torch.zeros(()))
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
  if 'leaf' in t: y=y+self.source_bias*g(t['leaf'])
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
 auxw,prod=ARMS[a.arm]
 dn=np.vstack([D['old__dense'],D['leaf__dense']]); mu,sd=dn.mean(0),dn.std(0)+1e-6
 nsparse=int(max(D[f'{s}__sparse'].max() for s in ('old','leaf','leafho','oldho','ext')))
 def tensors(n): return dict(fr=torch.tensor(D[f'{n}__fold_r'].astype(np.int64)),
  fb=torch.tensor(D[f'{n}__fold_b'].astype(np.int64)), side=torch.tensor(D[f'{n}__side'].astype(np.int64)),
  sp=torch.tensor(D[f'{n}__sparse'].astype(np.int64)),
  dn=torch.tensor(((D[f'{n}__dense']-mu)/sd).astype(np.float32)))
 old,leaf=tensors('old'),tensors('leaf'); n_old,n_leaf=len(old['side']),len(leaf['side'])
 tr={}
 for k in old:
  if k=='sp' and old[k].shape[1]!=leaf[k].shape[1]:
   w=max(old[k].shape[1],leaf[k].shape[1])
   p=lambda t: torch.cat([t,torch.full((len(t),w-t.shape[1]),nsparse,dtype=t.dtype)],1) if t.shape[1]<w else t
   tr[k]=torch.cat([p(old[k]),p(leaf[k])])
  else: tr[k]=torch.cat([old[k],leaf[k]])
 tr['leaf']=torch.cat([torch.zeros(n_old),torch.ones(n_leaf)])
 cp=np.concatenate([D['old__cp'],D['leaf__cp']]); side=tr['side'].numpy()
 label_stm=np.where(side==0,2.8*np.clip(cp,-1500,1500),-2.8*np.clip(cp,-1500,1500))
 p=1/(1+np.exp(-label_stm/S))
 if prod:
  result=np.concatenate([D['old__result'],np.full(n_leaf,np.nan)])
  res_stm=np.where(side==0,result,1-result)
  p=np.where(np.isnan(result),p,0.7*p+0.3*res_stm)
 tgt=torch.tensor(p.astype(np.float32))
 aux_t=dict(cap=torch.tensor(D['aux_cap'].astype(np.float32)),chk=torch.tensor(D['aux_chk'].astype(np.float32)),
  typ=torch.tensor(D['aux_typ'].astype(np.int64)),gap=torch.tensor(D['aux_gap'].astype(np.float32)))
 main_len=n_old+3*n_leaf; steps_ep=math.ceil(main_len/BS); total=steps_ep*EPOCHS
 idx=np.concatenate([np.arange(n_old)]*10+[n_old+np.arange(n_leaf)]*3)
 net=Net(a.seed,nsparse,D['old__dense'].shape[1],auxw>0)
 decay=[q for n_,q in net.named_parameters() if q.ndim>1 and not n_.startswith(('tsp','tdn','h_'))]
 nodecay=[q for n_,q in net.named_parameters() if q.ndim<=1 and n_!='source_bias' and not n_.startswith(('tsp','tdn','h_'))]
 groups=[dict(params=decay,weight_decay=3e-5),dict(params=nodecay,weight_decay=0.0),
         dict(params=[net.source_bias],weight_decay=0.0,lr=1e-2),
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
 preds={k:predict(net,tensors(k)) for k in ('ext','leafho','oldho')}
 meta=dict(arm=a.arm,seed=a.seed,steps=total,auxw=auxw,prod=prod,n_old=n_old,n_leaf=n_leaf,
  nsparse=nsparse,source_bias_points=float(net.source_bias)*S,loss_hist=hist,
  dn_mu=mu.tolist(),dn_sd=sd.tolist(),torch=torch.__version__,
  data_sha256=hashlib.sha256(open(a.data,'rb').read()).hexdigest(),secs=round(time.time()-t0,1))
 os.makedirs(os.path.dirname(os.path.abspath(a.out)),exist_ok=True)
 weights={f'w_{k}':v.detach().numpy() for k,v in net.state_dict().items() if not k.startswith('h_')}
 np.savez(a.out,**preds,**weights,meta=np.array(json.dumps(meta)))
 print(json.dumps({k:meta[k] for k in ('arm','seed','steps','source_bias_points','loss_hist','secs')}),flush=True)
if __name__=='__main__': main()
