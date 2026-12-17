#!/usr/bin/env python3
"""第一个小网络训练(规格见 NET_SPEC.md,判据见 PREREG.md)。

PyTorch CPU 而不是纯 numpy:特征表是稀疏加和,EmbeddingBag 的
前向/反向都是现成的稀疏核;numpy 版要么稠密化 1260 维白烧
算力,要么 np.add.at 慢到没法看。CI 里 pip 装 CPU 版,几分钟。

用法: train.py --config A --out out-A [--epochs 160] [--subset N]
产物: <out>/small-net1.bin, ref-vectors.json, train-log.json
"""
import argparse, json, math, os, struct, time
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

S = 1120.0            # 胜率尺度,咱分(=2.8*400cp,标定见 NET_SPEC §6)
LAMBDA = 0.7
CLIP_CP = 1500
CP2OURS = 2.8
CONFIGS = {
    'A': dict(lr=1.5e-3, wd=1e-4, seed=20261217),
    'B': dict(lr=1.5e-3, wd=1e-4, seed=7),
    'C': dict(lr=1e-3,   wd=1e-3, seed=20261217),
    'D': dict(lr=2.5e-3, wd=3e-5, seed=20261217),
    # 第二轮(见 PREREG 修订记录):A-D 的 val 最优全在 6-9 epoch,排程长十倍
    'E': dict(lr=1.5e-3, wd=1e-4, seed=20261217, epochs=20),
    'F': dict(lr=1e-3,   wd=1e-3, seed=20261217, epochs=20),
    'G': dict(lr=2.5e-3, wd=3e-5, seed=20261217, epochs=14),
    'H': dict(lr=1.5e-3, wd=0.05, seed=20261217, epochs=30),
    'I': dict(lr=1.5e-3, wd=0.2,  seed=20261217, epochs=30),
    'J': dict(lr=8e-4,   wd=0.05, seed=20261217, epochs=40),
}

class Net(nn.Module):
    def __init__(self):
        super().__init__()
        self.ft = nn.EmbeddingBag(1261, 128, mode='sum', padding_idx=1260)
        self.ft_bias = nn.Parameter(torch.zeros(128))
        self.l1 = nn.Linear(256, 32); self.l2 = nn.Linear(32, 32); self.out = nn.Linear(32, 1)
        nn.init.normal_(self.ft.weight, 0, 0.05)
        with torch.no_grad(): self.ft.weight[1260].zero_()
        for layer, std in ((self.l1, 0.08), (self.l2, 0.12), (self.out, 0.10)):
            nn.init.normal_(layer.weight, 0, std); nn.init.zeros_(layer.bias)
    def forward(self, fr, fb, side):
        ar = self.ft(fr) + self.ft_bias
        ab = self.ft(fb) + self.ft_bias
        m = (side == 0).unsqueeze(1)
        x = torch.cat([torch.where(m, ar, ab), torch.where(m, ab, ar)], 1).clamp(0, 1)
        x = self.l1(x).clamp(0, 1)
        x = self.l2(x).clamp(0, 1)
        return self.out(x).squeeze(1)          # raw; 行棋方分 = 1120*raw

def mirror_table():
    t = np.arange(1261)
    for i in range(1260):
        rest, sq = divmod(i, 90); y, x = divmod(sq, 9)
        t[i] = rest * 90 + y * 9 + (8 - x)
    return torch.tensor(t, dtype=torch.long)

def load(path, split):
    d = np.load(path); m = d['split'] == split
    cp = np.clip(d['cp_red10'][m].astype(np.float64), -CLIP_CP, CLIP_CP)
    side = d['side'][m].astype(np.int64)
    label_red = CP2OURS * cp
    label_stm = np.where(side == 0, label_red, -label_red)
    p_label = 1 / (1 + np.exp(-label_stm / S))
    res = d['result_red'][m].astype(np.float64)
    res_stm = np.where(side == 0, res, 1 - res)
    target = np.where(np.isnan(res), p_label, LAMBDA * p_label + (1 - LAMBDA) * res_stm)
    return dict(fr=torch.tensor(d['feats_red'][m].astype(np.int64)),
                fb=torch.tensor(d['feats_black'][m].astype(np.int64)),
                side=torch.tensor(side),
                target=torch.tensor(target, dtype=torch.float32),
                label_red=label_red, flag=d['flag'][m], phase=d['phase'][m],
                src=d['src'][m], result_red=res, game=d['game'][m])

@torch.no_grad()
def predict_red(net, ds, bs=16384):
    net.eval(); out = []
    for i in range(0, len(ds['side']), bs):
        raw = net(ds['fr'][i:i+bs], ds['fb'][i:i+bs], ds['side'][i:i+bs]).numpy()
        stm = S * raw
        out.append(np.where(ds['side'][i:i+bs].numpy() == 0, stm, -stm))
    return np.concatenate(out)

@torch.no_grad()
def val_metrics(net, ds):
    pred = predict_red(net, ds)
    side = ds['side'].numpy()
    stm = np.where(side == 0, pred, -pred)
    loss = float(np.mean((1/(1+np.exp(-stm/S)) - ds['target'].numpy()) ** 2))
    normal = ds['flag'] == 0
    rmse = float(np.sqrt(np.mean((pred[normal] - ds['label_red'][normal]) ** 2)))
    # val 上网络分对标签分的回归斜率(看幅度收缩,只报不调)
    a = np.polyfit(ds['label_red'][normal], pred[normal], 1)
    return dict(val_loss=loss, val_rmse_normal=rmse,
                val_slope=float(a[0]), val_intercept=float(a[1]))

def export(net, ds_val, outdir, meta):
    os.makedirs(outdir, exist_ok=True)
    sd = {k: v.detach().numpy().astype('<f4') for k, v in net.state_dict().items()}
    parts = [sd['ft.weight'][:1260], sd['ft_bias'], sd['l1.weight'], sd['l1.bias'],
             sd['l2.weight'], sd['l2.bias'], sd['out.weight'][0], sd['out.bias']]
    blob = b'CQNN1\0\0\0' + struct.pack('<5if', 1, 1260, 128, 32, 32, S)
    blob += b''.join(np.ascontiguousarray(p).tobytes() for p in parts)
    open(os.path.join(outdir, 'small-net1.bin'), 'wb').write(blob)
    # 自检:按 NET_SPEC §3 用 numpy 从 bin 重算,跟 torch 对齐
    w = read_bin(os.path.join(outdir, 'small-net1.bin'))
    ref = []
    idx = np.linspace(0, len(ds_val['side']) - 1, 16).astype(int)
    torch_pred = predict_red(net, ds_val)
    max_err = 0.0
    for i in idx:
        board = board_from_feats(ds_val['fr'][i].numpy())
        side = int(ds_val['side'][i])
        score = numpy_eval(w, board, side)
        max_err = max(max_err, abs(score - float(torch_pred[i])))
        ref.append(dict(board=board, side=side, score_red=score))
    assert max_err < 0.01, f'导出自检失败 max_err={max_err}'
    meta['export_selfcheck_max_err_ours'] = max_err
    meta['bin_bytes'] = len(blob)
    json.dump(ref, open(os.path.join(outdir, 'ref-vectors.json'), 'w'), indent=1)
    json.dump(meta, open(os.path.join(outdir, 'train-log.json'), 'w'), indent=1)
    print('export ok, selfcheck max err', max_err, 'bytes', len(blob), flush=True)

def read_bin(path):
    data = open(path, 'rb').read()
    assert data[:8] == b'CQNN1\0\0\0'
    ver, nfeat, acc, h1, h2, scale = struct.unpack('<5if', data[8:32])
    assert (ver, nfeat, acc, h1, h2) == (1, 1260, 128, 32, 32)
    a = np.frombuffer(data[32:], dtype='<f4').astype(np.float64); o = 0; w = {'scale': scale}
    for k, shape in (('ft', (1260, 128)), ('ft_bias', (128,)), ('l1_w', (32, 256)),
                     ('l1_b', (32,)), ('l2_w', (32, 32)), ('l2_b', (32,)),
                     ('out_w', (32,)), ('out_b', (1,))):
        n = int(np.prod(shape)); w[k] = a[o:o+n].reshape(shape); o += n
    assert o == len(a)
    return w

def board_from_feats(fr):
    b = [-1] * 90
    for idx in fr:
        if idx >= 1260: continue
        rel, rem = divmod(int(idx), 630); t, sq = divmod(rem, 90)
        b[sq] = t + (0 if rel == 0 else 7)     # 红视角:rel0=红,格子没翻
    return b

def numpy_eval(w, board, side):
    accs = []
    for persp in (0, 1):
        a = w['ft_bias'].copy()
        for i, code in enumerate(board):
            if code < 0: continue
            rel = 0 if ((code < 7) == (persp == 0)) else 1
            y, x = divmod(i, 9)
            if persp == 1: y = 9 - y
            a += w['ft'][((rel * 7) + code % 7) * 90 + y * 9 + x]
        accs.append(a)
    x = np.clip(np.concatenate([accs[side], accs[1 - side]]), 0, 1)
    x = np.clip(w['l1_w'] @ x + w['l1_b'], 0, 1)
    x = np.clip(w['l2_w'] @ x + w['l2_b'], 0, 1)
    stm = w['scale'] * float(w['out_w'] @ x + w['out_b'][0])
    return stm if side == 0 else -stm

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--config', default='A'); ap.add_argument('--out', default='out-A')
    ap.add_argument('--data', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'train-val.npz'))
    ap.add_argument('--epochs', type=int, default=0); ap.add_argument('--batch', type=int, default=8192)
    ap.add_argument('--subset', type=int, default=0); ap.add_argument('--threads', type=int, default=0)
    ap.add_argument('--seed', type=int, default=0)          # 覆盖配置种子(学习曲线用)
    ap.add_argument('--tier', default='')                   # lc-subsets.json 里的档名,空=全量
    ap.add_argument('--tier-file', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'learning-curve', 'lc-subsets.json'))
    a = ap.parse_args()
    if a.threads: torch.set_num_threads(a.threads)
    cfg = dict(CONFIGS[a.config])
    if a.seed: cfg['seed'] = a.seed
    if not a.epochs: a.epochs = cfg.get('epochs', 160)
    torch.manual_seed(cfg['seed']); np.random.seed(cfg['seed'] % 2**31)
    tr = load(a.data, 0); va = load(a.data, 1)
    if a.subset:
        for k in tr: tr[k] = tr[k][:a.subset]
    if a.tier:
        spec = json.load(open(a.tier_file))['games'][a.tier]
        keep = np.zeros(len(tr['side']), bool)
        for s_, gs in spec.items():
            keep |= (tr['src'] == int(s_)) & np.isin(tr['game'], gs)
        j = np.where(keep)[0]
        for k in tr: tr[k] = tr[k][j] if isinstance(tr[k], np.ndarray) else tr[k][torch.tensor(j)]
        print('tier', a.tier, 'rows', len(j), flush=True)
    n = len(tr['side']); print(f"config {a.config} {cfg} train {n} val {len(va['side'])} threads {torch.get_num_threads()}", flush=True)
    net = Net()
    decay = [p for nm, p in net.named_parameters() if p.ndim > 1]
    nodecay = [p for nm, p in net.named_parameters() if p.ndim <= 1]
    opt = torch.optim.AdamW([dict(params=decay, weight_decay=cfg['wd']),
                             dict(params=nodecay, weight_decay=0.0)], lr=cfg['lr'])
    steps_per = math.ceil(n / a.batch); total = steps_per * a.epochs
    def lr_at(step):
        warm = steps_per * 2
        if step < warm: return step / max(warm, 1)
        t = (step - warm) / max(total - warm, 1)
        return 0.02 + 0.98 * 0.5 * (1 + math.cos(math.pi * t))
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lr_at)
    mir = mirror_table(); g = torch.Generator().manual_seed(cfg['seed'] + 1)
    hist = []; best = (1e9, None, -1); t0 = time.time()
    for ep in range(a.epochs):
        net.train(); perm = torch.randperm(n, generator=g); tot = 0.0
        for i in range(0, n, a.batch):
            j = perm[i:i+a.batch]
            fr, fb = tr['fr'][j], tr['fb'][j]
            m = torch.rand(len(j), 1, generator=g) < 0.5     # 左右镜像增广
            fr = torch.where(m, mir[fr], fr); fb = torch.where(m, mir[fb], fb)
            raw = net(fr, fb, tr['side'][j])
            loss = F.mse_loss(torch.sigmoid(raw), tr['target'][j])  # sigmoid(1120raw/1120)
            opt.zero_grad(); loss.backward()
            nn.utils.clip_grad_norm_(net.parameters(), 5.0)
            opt.step(); sched.step(); tot += float(loss) * len(j)
        vm = val_metrics(net, va)
        hist.append(dict(epoch=ep, train_loss=tot / n, **vm, secs=round(time.time() - t0, 1)))
        if vm['val_loss'] < best[0]:
            best = (vm['val_loss'], {k: v.detach().clone() for k, v in net.state_dict().items()}, ep)
        if ep % 5 == 0 or ep == a.epochs - 1:
            print(hist[-1], flush=True)
    net.load_state_dict(best[1])
    final = val_metrics(net, va)
    meta = dict(config=a.config, cfg=cfg, tier=a.tier or 'full', epochs=a.epochs, batch=a.batch, train_n=n,
                val_n=len(va['side']), best_epoch=best[2], best_val=final,
                last=hist[-1], history=hist, wall_secs=round(time.time() - t0, 1),
                torch=torch.__version__, threads=torch.get_num_threads())
    print('BEST', a.config, 'epoch', best[2], final, flush=True)
    export(net, va, a.out, meta)

if __name__ == '__main__':
    main()
