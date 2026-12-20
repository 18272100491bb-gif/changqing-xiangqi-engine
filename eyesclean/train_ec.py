#!/usr/bin/env python3
"""眼睛干净重测:SM03配方钉死(旧+叶面x0.3+来源偏移,考试关偏移),只换眼睛四臂。
折叠无威胁路径跟 ../eyes/source-mark/train_sm.py 逐位同;威胁/对齐搬 ../eyes/train.py 原样。"""
import argparse, hashlib, json, math, os, time
import numpy as np
import torch, torch.nn as nn
S=1120.0; BS=8192; EPOCHS=24
ARMS={'SM03':('fold',False),'SM03T':('fold',True),'SM03A':('align',False),'SM03AT':('align',True)}
class Net(nn.Module):
 def __init__(self, eyes, threat, seed, nsparse, ndense):
  super().__init__(); self.pad=700 if eyes=='fold' else 1260; acc=128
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
  self.source_bias=nn.Parameter(torch.zeros(()))
 def forward(self,t,j=None):
  g=(lambda x: x if j is None else x[j])
  fr,fb,side=g(t['fr']),g(t['fb']),g(t['side'])
  ar,ab=self.ft(fr)+self.ft_bias, self.ft(fb)+self.ft_bias
  m=(side==0).unsqueeze(1)
  x=torch.cat([torch.where(m,ar,ab),torch.where(m,ab,ar)],1).clamp(0,1)
  x=self.l2(self.l1(x).clamp(0,1)).clamp(0,1)
  y=self.out(x).squeeze(1)
  if self.threat: y=y+self.tsp(g(t['sp'])).squeeze(1)+self.tdn(g(t['dn'])).squeeze(1)
  if 'leaf' in t: y=y+self.source_bias*g(t['leaf'])  # 考卷张量不带 leaf 键,偏移天然关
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
 ap.add_argument('--data',default=os.path.join(os.path.dirname(os.path.abspath(__file__)),'slim.npz'))
 ap.add_argument('--out',required=True); a=ap.parse_args()
 torch.set_num_threads(1); t0=time.time()
 z=np.load(a.data); D={k:z[k] for k in z.files}
 eyes,threat=ARMS[a.arm]
 dn=np.vstack([D['old__dense'],D['leaf__dense']]); mu,sd=dn.mean(0),dn.std(0)+1e-6
 nsparse=int(max(D[f'{s}__sparse'].max() for s in ('old','leaf','leafho','oldho','ext')))
 def tensors(n): return dict(fr=torch.tensor(D[f'{n}__{eyes}_r'].astype(np.int64)),
  fb=torch.tensor(D[f'{n}__{eyes}_b'].astype(np.int64)), side=torch.tensor(D[f'{n}__side'].astype(np.int64)),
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
 tgt=torch.tensor((1/(1+np.exp(-label_stm/S))).astype(np.float32))
 w=torch.ones(len(cp))
 main_len=n_old+3*n_leaf; steps_ep=math.ceil(main_len/BS); total=steps_ep*EPOCHS
 idx=np.concatenate([np.arange(n_old)]*10+[n_old+np.arange(n_leaf)]*3)  # x0.3,跟train_sm逐字同
 net=Net(eyes,threat,a.seed,nsparse,D['old__dense'].shape[1])
 decay=[q for n_,q in net.named_parameters() if q.ndim>1 and not n_.startswith(('tsp','tdn'))]
 nodecay=[q for n_,q in net.named_parameters() if q.ndim<=1 and n_!='source_bias' and not n_.startswith(('tsp','tdn'))]
 groups=[dict(params=decay,weight_decay=3e-5),dict(params=nodecay,weight_decay=0.0),
         dict(params=[net.source_bias],weight_decay=0.0,lr=1e-2)]
 if threat:
  groups.append(dict(params=[net.tsp.weight,net.tdn.weight],weight_decay=3e-4))
  groups.append(dict(params=[net.tdn.bias],weight_decay=0.0))
 opt=torch.optim.AdamW(groups,lr=2.5e-3)
 def lr_at(step):
  warm=steps_ep*2
  if step<warm: return step/max(warm,1)
  t=(step-warm)/max(total-warm,1); return 0.02+0.98*0.5*(1+math.cos(math.pi*t))
 sched=torch.optim.lr_scheduler.LambdaLR(opt,lr_at)
 rng=np.random.default_rng(a.seed+1); order=rng.permutation(idx); pos=0; b_hist=[]
 for step in range(total):
  batch=[]
  while len(batch)<BS:
   take=order[pos:pos+BS-len(batch)]; batch.extend(take.tolist()); pos+=len(take)
   if pos>=len(order): order=rng.permutation(idx); pos=0
  j=torch.tensor(batch)
  loss=(w[j]*(torch.sigmoid(net(tr,j))-tgt[j])**2).sum()/w[j].sum()
  opt.zero_grad(); loss.backward(); nn.utils.clip_grad_norm_(net.parameters(),5.0); opt.step(); sched.step()
  if step%40==0 or step==total-1: b_hist.append([step,round(float(net.source_bias)*S,1)])
 preds={k:predict(net,tensors(k)) for k in ('ext','leafho','oldho')}
 extra={}
 if threat:
  extra['tsp_w']=net.tsp.weight.detach().numpy().flatten()
  extra['tdn_w']=net.tdn.weight.detach().numpy().flatten()
 meta=dict(arm=a.arm,seed=a.seed,steps=total,n_old=n_old,n_leaf=n_leaf,idx_len=int(len(idx)),
  params=int(sum(q.numel() for q in net.parameters())),nsparse=nsparse,
  source_bias_points=float(net.source_bias)*S,source_bias_hist=b_hist,
  torch=torch.__version__,numpy=np.__version__,
  data_sha256=hashlib.sha256(open(a.data,'rb').read()).hexdigest(),secs=round(time.time()-t0,1))
 os.makedirs(os.path.dirname(os.path.abspath(a.out)),exist_ok=True)
 np.savez(a.out,**preds,**extra,meta=np.array(json.dumps(meta)))
 print(json.dumps(meta),flush=True)
if __name__=='__main__': main()
