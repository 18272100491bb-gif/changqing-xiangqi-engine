#!/usr/bin/env python3
"""网络 v2 训练:多臂同协议,只换特征/数据一个变量。

协议逐字沿用 v1 赢家 G(train.py):胜率空间 MSE,S=1120,λ=0.7(无结果项的纯分数),
标签截 ±1500cp×2.8,AdamW lr2.5e-3 wd3e-5,14 epoch,批 8192,余弦退火,
按安静 val 损失选检查点。raw 臂保留随机镜像增广;canon/fold 臂增广是恒等操作,不做。

臂:
  raw        v1 复刻(同种子基线)
  fold       朴素逐子折叠 700 特征
  canon      规范化朝向 1260
  canonkr    canon + 王相对 32 维增量累加器(128+32/视角)
  canonkr96  96+32,稠密层跟 v1 同宽(同速版)
  +fork1/+fork4 后缀:并入分叉训练行,损失权重 1 / 4

评估:安静 val(损失/RMSE normal/斜率截距/分阶段/王离位子集)+ fork-val 干净对
(正招子>实走子排序率、子局面 RMSE、父局面相对深度16的乐观量)。
fork-val 不选检查点。holdout 不碰(赢家最后单独碰一次)。
"""
import argparse, json, math, os, time
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

BASE = os.path.dirname(os.path.abspath(__file__))
S, LAMBDA, CLIP_CP, CP2OURS = 1120.0, 0.7, 1500, 2.8
ARMS = {
    'raw':       dict(feat=('feats_red','feats_black'), nfeat=1260, acc=128, kr=0,  augment=True),
    'fold':      dict(feat=('fold_r','fold_b'),         nfeat=700,  acc=128, kr=0,  augment=False),
    'canon':     dict(feat=('canon_r','canon_b'),       nfeat=1260, acc=128, kr=0,  augment=False),
    'canonkr':   dict(feat=('canon_r','canon_b'),       nfeat=1260, acc=128, kr=32, augment=False),
    'canonkr96': dict(feat=('canon_r','canon_b'),       nfeat=1260, acc=96,  kr=32, augment=False),
    'align':     dict(feat=('align_r','align_b'), nfeat=1260, acc=128, kr=0,  augment=False),
    'alignkr':   dict(feat=('align_r','align_b'), nfeat=1260, acc=128, kr=32, augment=False, krfeat=('kr2_r','kr2_b')),
    'alignkr96': dict(feat=('align_r','align_b'), nfeat=1260, acc=96,  kr=32, augment=False, krfeat=('kr2_r','kr2_b')),
    # foldkr 是主候选:底表折叠(逐子,增量免费)+ 32维王相对带同翼/异翼关系回来;
    # 朝向翻转只作废 32 维小累加器,速度债接近零。96+32 跟 v1 稠密层同宽。
    'foldkr':    dict(feat=('fold_r','fold_b'),   nfeat=700,  acc=128, kr=32, augment=False, krfeat=('kr2_r','kr2_b')),
    'foldkr96':  dict(feat=('fold_r','fold_b'),   nfeat=700,  acc=96,  kr=32, augment=False, krfeat=('kr2_r','kr2_b')),
    'fold160':   dict(feat=('fold_r','fold_b'),   nfeat=700,  acc=160, kr=0,  augment=False),
}

class Net(nn.Module):
    def __init__(self, cfg):
        super().__init__(); self.cfg = cfg
        self.ft = nn.EmbeddingBag(cfg['nfeat']+1, cfg['acc'], mode='sum', padding_idx=cfg['nfeat'])
        self.ft_bias = nn.Parameter(torch.zeros(cfg['acc']))
        if cfg['kr']:
            self.kr = nn.EmbeddingBag(1441, cfg['kr'], mode='sum', padding_idx=1440)
            self.kr_bias = nn.Parameter(torch.zeros(cfg['kr']))
            nn.init.normal_(self.kr.weight, 0, 0.05)
            with torch.no_grad(): self.kr.weight[1440].zero_()
        w = 2 * (cfg['acc'] + cfg['kr'])
        self.l1 = nn.Linear(w, 32); self.l2 = nn.Linear(32, 32); self.out = nn.Linear(32, 1)
        nn.init.normal_(self.ft.weight, 0, 0.05)
        with torch.no_grad(): self.ft.weight[cfg['nfeat']].zero_()
        for layer, std in ((self.l1,0.08),(self.l2,0.12),(self.out,0.10)):
            nn.init.normal_(layer.weight, 0, std); nn.init.zeros_(layer.bias)
    def forward(self, fr, fb, side, krr=None, krb=None):
        ar, ab = self.ft(fr) + self.ft_bias, self.ft(fb) + self.ft_bias
        if self.cfg['kr']:
            ar = torch.cat([ar, self.kr(krr) + self.kr_bias], 1)
            ab = torch.cat([ab, self.kr(krb) + self.kr_bias], 1)
        m = (side == 0).unsqueeze(1)
        x = torch.cat([torch.where(m, ar, ab), torch.where(m, ab, ar)], 1).clamp(0, 1)
        x = self.l2(self.l1(x).clamp(0,1)).clamp(0, 1)
        return self.out(x).squeeze(1)

def targets(cp_red, side, result):
    cp = np.clip(cp_red.astype(np.float64), -CLIP_CP, CLIP_CP)
    label_red = CP2OURS * cp
    label_stm = np.where(side == 0, label_red, -label_red)
    p = 1 / (1 + np.exp(-label_stm / S))
    res_stm = np.where(side == 0, result, 1 - result)
    tgt = np.where(np.isnan(result), p, LAMBDA*p + (1-LAMBDA)*res_stm)
    return tgt.astype(np.float32), label_red

class DS:
    def __init__(self, d, cfg, mask, result=None, weight=None):
        self.fr = torch.tensor(d[cfg['feat'][0]][mask].astype(np.int64))
        self.fb = torch.tensor(d[cfg['feat'][1]][mask].astype(np.int64))
        self.krr = torch.tensor(d[cfg.get('krfeat',('kr_r','kr_b'))[0]][mask].astype(np.int64)) if cfg['kr'] else None
        self.krb = torch.tensor(d[cfg.get('krfeat',('kr_r','kr_b'))[1]][mask].astype(np.int64)) if cfg['kr'] else None
        self.side = d['side'][mask].astype(np.int64)
        self.flag, self.phase = d['flag'][mask], d['phase'][mask]
        res = (d['result_red'][mask].astype(np.float64) if result is None
               else np.full(mask.sum() if mask.dtype==bool else len(mask), np.nan))
        tgt, self.label_red = targets(d['cp_red10'][mask], self.side, res)
        self.target = torch.tensor(tgt)
        self.side_t = torch.tensor(self.side)
        self.w = torch.ones(len(self.side)) if weight is None else torch.full((len(self.side),), float(weight))
        self.raw_fr = d['feats_red'][mask] if 'feats_red' in d else None
    def __len__(self): return len(self.side)
    @staticmethod
    def cat(a, b):
        c = DS.__new__(DS)
        for k in ('fr','fb','krr','krb','target','side_t','w'):
            va, vb = getattr(a,k), getattr(b,k)
            setattr(c, k, None if va is None else torch.cat([va, vb]))
        for k in ('side','flag','phase','label_red'):
            setattr(c, k, np.concatenate([getattr(a,k), getattr(b,k)]))
        c.raw_fr = None
        return c

@torch.no_grad()
def predict_red(net, ds, bs=16384):
    net.eval(); out = []
    for i in range(0, len(ds), bs):
        sl = slice(i, i+bs)
        raw = net(ds.fr[sl], ds.fb[sl], ds.side_t[sl],
                  None if ds.krr is None else ds.krr[sl],
                  None if ds.krb is None else ds.krb[sl]).numpy()
        stm = S * raw
        out.append(np.where(ds.side[sl] == 0, stm, -stm))
    return np.concatenate(out)

def king_off_home(raw_fr):
    """任一王不在原位(红视角:红 K type4 sq85? y=9x=4 ->85;黑 k y=0x=4->4)。"""
    red_k = ((0*7+4)*90 + 85); black_k = ((1*7+4)*90 + 4)
    return ~(((raw_fr == red_k).any(1)) & ((raw_fr == black_k).any(1)))

def quiet_metrics(net, va):
    pred = predict_red(net, va)
    stm = np.where(va.side == 0, pred, -pred)
    loss = float(np.mean((1/(1+np.exp(-stm/S)) - va.target.numpy())**2))
    norm = va.flag == 0
    def rmse(m): return float(np.sqrt(np.mean((pred[m]-va.label_red[m])**2))) if m.sum() else None
    a = np.polyfit(va.label_red[norm], pred[norm], 1)
    off = king_off_home(va.raw_fr)
    return dict(val_loss=loss, val_rmse_normal=rmse(norm),
                val_slope=float(a[0]), val_intercept=float(a[1]),
                rmse_phase={str(p): rmse(norm & (va.phase==p)) for p in (0,1,2)},
                rmse_king_off=rmse(norm & off), n_king_off=int((norm&off).sum()),
                rmse_king_home=rmse(norm & ~off),
                bias_normal=float(np.median(pred[norm]-va.label_red[norm])))

def fork_metrics(net, fd, cfg, meta):
    ds = DS(fd, cfg, np.arange(len(meta)), result=np.nan)
    pred = predict_red(net, ds)
    by = {}
    for i, r in enumerate(meta): by.setdefault(r['item'], {})[r['kind']] = (i, r)
    pairs, opt, child_err = [], [], []
    for ii, kinds in by.items():
        rs = [r for _, r in kinds.values()]
        if not rs[0]['fork_val'] or any(r['leak'] for r in rs): continue
        if 'parent' in kinds:
            i, r = kinds['parent']
            # 乐观量:网络分(我方视角) - 深度16分(我方,cp*2.8,封顶口径照文件)
            ours = pred[i] if r['our_color']=='red' else -pred[i]
            if r['cp16_our_parent'] is not None and abs(r['cp16_our_parent']) < 1400:
                opt.append((r['phase'], r['our_color'], ours - 2.8*r['cp16_our_parent']))
        if {'best','played'} <= set(kinds):
            (ib, rb), (ip, rp) = kinds['best'], kinds['played']
            # 子局面行棋方是对手;转回父行棋方视角比大小
            sgn = 1 if kinds['parent'][1]['side']==0 else -1
            pairs.append(dict(ok=bool(sgn*pred[ib] > sgn*pred[ip]),
                              margin=float(sgn*(pred[ib]-pred[ip])),
                              true_gap=float(sgn*(ds.label_red[ib]-ds.label_red[ip])),
                              loss16=rb['loss_cp16'], phase=rb['phase']))
            child_err += [pred[ib]-ds.label_red[ib], pred[ip]-ds.label_red[ip]]
    big = [p for p in pairs if p['true_gap'] >= 140]
    return dict(
        n_pairs=len(pairs), pair_rank=float(np.mean([p['ok'] for p in pairs])) if pairs else None,
        n_pairs_gap140=len(big),
        pair_rank_gap140=float(np.mean([p['ok'] for p in big])) if big else None,
        margin_med=float(np.median([p['margin'] for p in pairs])) if pairs else None,
        child_rmse=float(np.sqrt(np.mean(np.square(child_err)))) if child_err else None,
        optimism_vs_d16_med=float(np.median([o[2] for o in opt])) if opt else None,
        optimism_mid_black=float(np.median([o[2] for o in opt if o[0]==1 and o[1]=='black'])) if any(o[0]==1 and o[1]=='black' for o in opt) else None,
        optimism_mid_red=float(np.median([o[2] for o in opt if o[0]==1 and o[1]=='red'])) if any(o[0]==1 and o[1]=='red' for o in opt) else None,
        n_optimism=len(opt))

def extra_metrics(net, ed, cfg, emeta):
    ds=DS(ed,cfg,np.arange(len(emeta)),result=np.nan); pred=predict_red(net,ds); out={}
    for sett,bad in (('bait_val','greedy'),('loss_holdout','played'),('loss_train','played')):
        by={}
        for i,r in enumerate(emeta):
            if r['set']==sett: by.setdefault(r['item'],{})[r['kind']]=(i,r)
        pairs=[]
        for ii,k in by.items():
            if {'best',bad} <= set(k):
                (ib,rb),(ip,rp)=k['best'],k[bad]
                sgn=1 if rb['side']==1 else -1  # 子行棋方是对手;父红(side0)->子side1,父视角=+红分
                pairs.append(dict(ok=bool(sgn*pred[ib]>sgn*pred[ip]),gap=float(sgn*(ds.label_red[ib]-ds.label_red[ip])),
                                  stratum=rb.get('stratum'),loss_cp16=rb.get('loss_cp16')))
        big=[p for p in pairs if p['gap']>=140]
        out[sett]=dict(n=len(pairs),rank=float(np.mean([p['ok'] for p in pairs])) if pairs else None,
            n_gap140=len(big),rank_gap140=float(np.mean([p['ok'] for p in big])) if big else None,
            by_stratum={s:dict(n=len([p for p in pairs if p['stratum']==s]),
                rank=float(np.mean([p['ok'] for p in pairs if p['stratum']==s])) if any(p['stratum']==s for p in pairs) else None)
                for s in ('S1','S2','S3','S4')} if sett=='bait_val' else None)
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--arm', required=True); ap.add_argument('--seed', type=int, default=20261217)
    ap.add_argument('--epochs', type=int, default=14); ap.add_argument('--batch', type=int, default=8192)
    ap.add_argument('--fork-weight', type=float, default=0.0)
    ap.add_argument('--bait-weight', type=float, default=0.0)
    ap.add_argument('--loss-weight', type=float, default=4.0)
    ap.add_argument('--out', default=''); ap.add_argument('--threads', type=int, default=4)
    ap.add_argument('--wd', type=float, default=3e-5); ap.add_argument('--lr', type=float, default=2.5e-3)
    a = ap.parse_args()
    torch.set_num_threads(a.threads)
    cfg = ARMS[a.arm]
    torch.manual_seed(a.seed); np.random.seed(a.seed % 2**31)
    d = np.load(os.path.join(BASE, 'v1-features.npz'))
    have_fork = os.path.exists(os.path.join(BASE, 'fork-features.npz'))
    fd = np.load(os.path.join(BASE, 'fork-features.npz')) if have_fork else None
    meta = json.load(open(os.path.join(BASE, 'fork-rows.json'))) if have_fork else []
    assert have_fork or not a.fork_weight, '分叉数据还没备好,不能带 fork 权重训'
    tr = DS(d, cfg, d['split'] == 0); va = DS(d, cfg, d['split'] == 1)
    n_fork = 0
    if a.fork_weight:
        use = np.array([r['use'] for r in meta])
        fk = DS(fd, cfg, use, result=np.nan, weight=a.fork_weight)
        n_fork = len(fk); tr = DS.cat(tr, fk)
    ed = np.load(os.path.join(BASE,'extra-features.npz')); emeta=json.load(open(os.path.join(BASE,'extra-rows.json')))
    n_extra={}
    for sett,w in (('bait_train',a.bait_weight),('loss_train',a.loss_weight)):
        if w:
            use=np.array([r['use'] and r['set']==sett for r in emeta])
            dsx=DS(ed,cfg,use,result=np.nan,weight=w); n_extra[sett]=len(dsx); tr=DS.cat(tr,dsx)
    net = Net(cfg)
    npar = sum(p.numel() for p in net.parameters())
    decay = [p for _, p in net.named_parameters() if p.ndim > 1]
    nodecay = [p for _, p in net.named_parameters() if p.ndim <= 1]
    opt = torch.optim.AdamW([dict(params=decay, weight_decay=a.wd),
                             dict(params=nodecay, weight_decay=0.0)], lr=a.lr)
    n = len(tr); steps = math.ceil(n/a.batch); total = steps*a.epochs
    def lr_at(step):
        warm = steps*2
        if step < warm: return step/max(warm,1)
        t = (step-warm)/max(total-warm,1)
        return 0.02 + 0.98*0.5*(1+math.cos(math.pi*t))
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lr_at)
    mir = torch.arange(1261)
    for i in range(1260):
        rest, sq = divmod(i, 90); y, x = divmod(sq, 9); mir[i] = rest*90 + y*9 + (8-x)
    g = torch.Generator().manual_seed(a.seed+1)
    hist, best, t0 = [], (1e9, None, -1), time.time()
    for ep in range(a.epochs):
        net.train(); perm = torch.randperm(n, generator=g)
        for i in range(0, n, a.batch):
            j = perm[i:i+a.batch]; fr, fb = tr.fr[j], tr.fb[j]
            if cfg['augment']:
                m = torch.rand(len(j),1,generator=g) < 0.5
                fr = torch.where(m, mir[fr], fr); fb = torch.where(m, mir[fb], fb)
            raw = net(fr, fb, tr.side_t[j],
                      None if tr.krr is None else tr.krr[j],
                      None if tr.krb is None else tr.krb[j])
            se = (torch.sigmoid(raw) - tr.target[j])**2
            loss = (se * tr.w[j]).sum() / tr.w[j].sum()
            opt.zero_grad(); loss.backward()
            nn.utils.clip_grad_norm_(net.parameters(), 5.0); opt.step(); sched.step()
        vm = quiet_metrics(net, va)
        hist.append(dict(epoch=ep, val_loss=vm['val_loss'], val_rmse=vm['val_rmse_normal'],
                         secs=round(time.time()-t0,1)))
        if vm['val_loss'] < best[0]:
            best = (vm['val_loss'], {k: v.detach().clone() for k,v in net.state_dict().items()}, ep)
        print(a.arm, a.seed, 'fw', a.fork_weight, hist[-1], flush=True)
    net.load_state_dict(best[1])
    res = dict(arm=a.arm, seed=a.seed, fork_weight=a.fork_weight, epochs=a.epochs, wd=a.wd, lr=a.lr,
               n_train=n, n_fork=n_fork, params=int(npar), best_epoch=best[2],
               wall_secs=round(time.time()-t0,1), history=hist,
               quiet=quiet_metrics(net, va), fork=fork_metrics(net, fd, cfg, meta) if have_fork else None, extra=extra_metrics(net,ed,cfg,emeta), bait_weight=a.bait_weight, loss_weight=a.loss_weight, n_extra=n_extra)
    out = a.out or os.path.join(BASE, 'runs', f"{a.arm}-fw{a.fork_weight:g}-s{a.seed}")
    os.makedirs(out, exist_ok=True)
    torch.save(net.state_dict(), os.path.join(out, 'model.pt'))
    json.dump(res, open(os.path.join(out, 'result.json'), 'w'), ensure_ascii=False, indent=1)
    print('RESULT', json.dumps({k: res[k] for k in ('arm','seed','fork_weight','best_epoch','wall_secs','params')}),
          json.dumps(res['quiet']), json.dumps(res['fork']), flush=True)

if __name__ == '__main__':
    main()
