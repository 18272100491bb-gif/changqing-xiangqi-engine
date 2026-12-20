#!/usr/bin/env python3
"""出题试点训练。4臂旧100k单独,480步,配对种子,纯分目标+辅助题(权重0.2写死)。
结构/初始化/数据顺序逐字照眼睛线 train.py,辅助头零初始化线性层从256宽隐藏层出。"""
import argparse, math, os, time
import numpy as np
import torch, torch.nn as nn
import torch.nn.functional as F
S=1120.0; BS=8192; TOTAL=480; AUXW=0.2
_z=None
def data(path):
 global _z
 if _z is None:
  z=np.load(path); _z={k:z[k] for k in z.files}
 return _z
def tensors(z,name):
 return dict(fr=torch.tensor(z[f'{name}__fold_r'].astype(np.int64)),
  fb=torch.tensor(z[f'{name}__fold_b'].astype(np.int64)),
  side=torch.tensor(z[f'{name}__side'].astype(np.int64)),
  sp=torch.tensor(z[f'{name}__sparse'].astype(np.int64)),
  dn=torch.tensor(((z[f'{name}__dense']-z['_dn_mu'])/z['_dn_sd']).astype(np.float32)))

class Net(nn.Module):
 def __init__(self, arm, seed, z):
  super().__init__(); self.arm=arm; self.pad=700; acc=128
  self.ft=nn.EmbeddingBag(self.pad+1,acc,mode='sum',padding_idx=self.pad)
  self.ft_bias=nn.Parameter(torch.zeros(acc))
  self.l1=nn.Linear(2*acc,32); self.l2=nn.Linear(32,32); self.out=nn.Linear(32,1)
  g=torch.Generator().manual_seed(seed)
  nn.init.normal_(self.ft.weight,0,0.05,generator=g)
  with torch.no_grad(): self.ft.weight[self.pad].zero_()
  g2=torch.Generator().manual_seed(seed+1000003)
  for layer,std in ((self.l1,0.08),(self.l2,0.12),(self.out,0.10)):
   nn.init.normal_(layer.weight,0,std,generator=g2); nn.init.zeros_(layer.bias)
  self.nsparse=int(z['_nsparse'])
  if arm=='OFT':
   self.tsp=nn.EmbeddingBag(self.nsparse+1,1,mode='sum',padding_idx=self.nsparse)
   self.tdn=nn.Linear(24,1)
   nn.init.zeros_(self.tsp.weight); nn.init.zeros_(self.tdn.weight); nn.init.zeros_(self.tdn.bias)
  if arm=='OB':
   self.h_bits=nn.Linear(256,self.nsparse); self.h_dn=nn.Linear(256,24)
   for h in (self.h_bits,self.h_dn): nn.init.zeros_(h.weight); nn.init.zeros_(h.bias)
  if arm=='OE':
   self.h_cap=nn.Linear(256,1); self.h_chk=nn.Linear(256,1)
   self.h_typ=nn.Linear(256,8); self.h_gap=nn.Linear(256,1)
   for h in (self.h_cap,self.h_chk,self.h_typ,self.h_gap): nn.init.zeros_(h.weight); nn.init.zeros_(h.bias)
 def hidden(self,t,j=None):
  g=(lambda x: x if j is None else x[j])
  fr,fb,side=g(t['fr']),g(t['fb']),g(t['side'])
  ar,ab=self.ft(fr)+self.ft_bias, self.ft(fb)+self.ft_bias
  m=(side==0).unsqueeze(1)
  return torch.cat([torch.where(m,ar,ab),torch.where(m,ab,ar)],1).clamp(0,1)
 def forward(self,t,j=None,aux=False):
  g=(lambda x: x if j is None else x[j])
  h=self.hidden(t,j)
  x=self.l2(self.l1(h).clamp(0,1)).clamp(0,1)
  y=self.out(x).squeeze(1)
  if self.arm=='OFT': y=y+self.tsp(g(t['sp'])).squeeze(1)+self.tdn(g(t['dn'])).squeeze(1)
  if not aux: return y
  if self.arm=='OB': return y,(self.h_bits(h),self.h_dn(h))
  if self.arm=='OE': return y,(self.h_cap(h).squeeze(1),self.h_chk(h).squeeze(1),self.h_typ(h),self.h_gap(h).squeeze(1))
  return y,None

@torch.no_grad()
def predict(net,t):
 net.eval(); out=[]
 for i in range(0,len(t['side']),16384):
  j=torch.arange(i,min(i+16384,len(t['side'])))
  raw=net(t,j).numpy(); out.append(np.where(t['side'][j].numpy()==0,S*raw,-S*raw))
 return np.concatenate(out)

def train(arm,seed,z,threads=4):
 torch.set_num_threads(threads); t0=time.time()
 tr=tensors(z,'old'); n=len(tr['side']); cp=z['old__cp']; side=tr['side'].numpy()
 label_stm=np.where(side==0,2.8*np.clip(cp,-1500,1500),-2.8*np.clip(cp,-1500,1500))
 tgt=torch.tensor((1/(1+np.exp(-label_stm/S))).astype(np.float32))
 # 辅助目标
 ns=int(z['_nsparse']); bits=torch.zeros(n,ns)
 sp=tr['sp']; mask=sp<ns
 bits.scatter_(1,torch.where(mask,sp,torch.zeros_like(sp)),mask.float())
 aux_t=dict(bits=bits,dn=tr['dn'],cap=torch.tensor(z['aux_cap'].astype(np.float32)),
  chk=torch.tensor(z['aux_chk'].astype(np.float32)),typ=torch.tensor(z['aux_typ'].astype(np.int64)),
  gap=torch.tensor(z['aux_gap'].astype(np.float32)))
 net=Net(arm,seed,z)
 decay=[q for nm,q in net.named_parameters() if q.ndim>1 and not nm.startswith(('tsp','tdn','h_'))]
 nodecay=[q for nm,q in net.named_parameters() if q.ndim<=1 and not nm.startswith(('tsp','tdn','h_'))]
 groups=[dict(params=decay,weight_decay=3e-5),dict(params=nodecay,weight_decay=0.0)]
 if arm=='OFT':
  groups.append(dict(params=[net.tsp.weight,net.tdn.weight],weight_decay=3e-4))
  groups.append(dict(params=[net.tdn.bias],weight_decay=0.0))
 heads=[q for nm,q in net.named_parameters() if nm.startswith('h_')]
 if heads: groups.append(dict(params=heads,weight_decay=0.0))
 opt=torch.optim.AdamW(groups,lr=2.5e-3)
 steps_ep=20  # 眼睛线混合集 steps_ep=ceil((100161+3*20858)/8192)=20,warmup同口径
 def lr_at(step):
  warm=steps_ep*2
  if step<warm: return step/max(warm,1)
  t=(step-warm)/max(TOTAL-warm,1); return 0.02+0.98*0.5*(1+math.cos(math.pi*t))
 sched=torch.optim.lr_scheduler.LambdaLR(opt,lr_at)
 rng=np.random.default_rng(seed+1); idx=np.arange(n)
 order=rng.permutation(idx); pos=0; hist=[]
 for step in range(TOTAL):
  batch=[]
  while len(batch)<BS:
   take=order[pos:pos+BS-len(batch)]; batch.extend(take.tolist()); pos+=len(take)
   if pos>=len(order): order=rng.permutation(idx); pos=0
  j=torch.tensor(batch)
  y,a=net(tr,j,aux=True)
  loss=((torch.sigmoid(y)-tgt[j])**2).mean(); al=None
  if arm=='OB':
   al=F.binary_cross_entropy_with_logits(a[0],aux_t['bits'][j])+F.mse_loss(a[1],aux_t['dn'][j])
  elif arm=='OE':
   al=(F.binary_cross_entropy_with_logits(a[0],aux_t['cap'][j])
      +F.binary_cross_entropy_with_logits(a[1],aux_t['chk'][j])
      +F.cross_entropy(a[2],aux_t['typ'][j])+F.mse_loss(a[3],aux_t['gap'][j]))
  if al is not None: loss=loss+AUXW*al
  if step%120==0 or step==TOTAL-1: hist.append((step,float(loss),float(al) if al is not None else None))
  opt.zero_grad(); loss.backward(); nn.utils.clip_grad_norm_(net.parameters(),5.0); opt.step(); sched.step()
 preds={k:predict(net,tensors(z,k)) for k in ('ext','leafho','oldho')}
 print(arm,seed,'steps',TOTAL,'params',sum(q.numel() for q in net.parameters()),
       'secs',round(time.time()-t0,1),'hist',hist,flush=True)
 return preds,net

if __name__=='__main__':
 ap=argparse.ArgumentParser(); ap.add_argument('--arm',required=True); ap.add_argument('--seed',type=int,required=True)
 ap.add_argument('--data',default='slim.npz'); ap.add_argument('--out',required=True)
 a=ap.parse_args(); z=data(a.data)
 pr,_=train(a.arm,a.seed,z)
 np.savez(a.out,**pr)
