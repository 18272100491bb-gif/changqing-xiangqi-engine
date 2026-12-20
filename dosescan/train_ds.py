#!/usr/bin/env python3
"""剂量细扫训练:折叠700路径逐字搬眼睛线 ../train.py,只加叶面专属可学习输出偏移
(训练时叶面行 y+b,考试关掉)和分数剂量 x0.3=旧x10+叶面x3。判据见 prereg.md。"""
import argparse, hashlib, json, math, os, time
import numpy as np
import torch, torch.nn as nn
S=1120.0; BS=8192; EPOCHS=24
# (叶面倍数,旧倍数,生产配方?,叶面用d24?)
ARMS={'O-C':(0,1,0,0),'SM01':(1,10,0,0),'SM02':(2,10,0,0),'SM03':(3,10,0,0),'SM05':(5,10,0,0),
 'P-O':(0,1,1,0),'P-SM03':(3,10,1,0),'SM03-D24':(3,10,0,1)}
class Net(nn.Module):
 def __init__(self, seed):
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
  self.source_bias=nn.Parameter(torch.zeros(()))  # 不吃随机数,初始化跟眼睛线逐位同
 def forward(self,t,j=None):
  g=(lambda x: x if j is None else x[j])
  fr,fb,side=g(t['fr']),g(t['fb']),g(t['side'])
  ar,ab=self.ft(fr)+self.ft_bias, self.ft(fb)+self.ft_bias
  m=(side==0).unsqueeze(1)
  x=torch.cat([torch.where(m,ar,ab),torch.where(m,ab,ar)],1).clamp(0,1)
  x=self.l2(self.l1(x).clamp(0,1)).clamp(0,1)
  y=self.out(x).squeeze(1)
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
 def tensors(n): return dict(fr=torch.tensor(D[f'{n}__fold_r'].astype(np.int64)),
  fb=torch.tensor(D[f'{n}__fold_b'].astype(np.int64)), side=torch.tensor(D[f'{n}__side'].astype(np.int64)))
 old,leaf=tensors('old'),tensors('leaf'); n_old,n_leaf=len(old['side']),len(leaf['side'])
 tr={k:torch.cat([old[k],leaf[k]]) for k in old}
 tr['leaf']=torch.cat([torch.zeros(n_old),torch.ones(n_leaf)])
 lm,om,prod,d24=ARMS[a.arm]
 cp=np.concatenate([D['old__cp'],D['leaf__cp24'] if d24 else D['leaf__cp']]); side=tr['side'].numpy()
 label_stm=np.where(side==0,2.8*np.clip(cp,-1500,1500),-2.8*np.clip(cp,-1500,1500))
 p=1/(1+np.exp(-label_stm/S))
 if prod:  # train_v2.py targets() 逐字:有结果行 0.7p+0.3结果,没结果纯分;叶面行没结果
  result=np.concatenate([D['old__result'],np.full(n_leaf,np.nan)])
  res_stm=np.where(side==0,result,1-result)
  p=np.where(np.isnan(result),p,0.7*p+0.3*res_stm)
 tgt=torch.tensor(p.astype(np.float32))
 w=torch.ones(len(cp))
 main_len=n_old+3*n_leaf; steps_ep=math.ceil(main_len/BS); total=steps_ep*EPOCHS
 idx=np.concatenate([np.arange(n_old)]*om+[n_old+np.arange(n_leaf)]*lm) if lm else np.arange(n_old)
 net=Net(a.seed)
 decay=[q for n_,q in net.named_parameters() if q.ndim>1]
 nodecay=[q for n_,q in net.named_parameters() if q.ndim<=1 and n_!='source_bias']
 groups=[dict(params=decay,weight_decay=3e-5),dict(params=nodecay,weight_decay=0.0),
         dict(params=[net.source_bias],weight_decay=0.0,lr=1e-2)]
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
 meta=dict(arm=a.arm,seed=a.seed,steps=total,n_old=n_old,n_leaf=n_leaf,idx_len=int(len(idx)),
  leaf_frac=float(lm*n_leaf/len(idx)) if lm else 0.0,source_bias_points=float(net.source_bias)*S,
  source_bias_hist=b_hist,torch=torch.__version__,numpy=np.__version__,
  data_sha256=hashlib.sha256(open(a.data,'rb').read()).hexdigest(),secs=round(time.time()-t0,1))
 os.makedirs(os.path.dirname(os.path.abspath(a.out)),exist_ok=True)
 np.savez(a.out,**preds,meta=np.array(json.dumps(meta)))
 print(json.dumps(meta),flush=True)
if __name__=='__main__': main()
