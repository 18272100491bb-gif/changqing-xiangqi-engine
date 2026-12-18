#!/usr/bin/env python3
"""CI 一组训练。配置表写死在这里,改组要改这里并重新登记 dispatch。

接手后重排(2026-12-18):前任的 g1-g4 把大半机时花在 canon(哈希朝向)的
正则扫上,还没种子配对。这一版先回答三件事,每臂 3 粒种子同配方 G:
  ① 折叠/对齐 vs v1 raw(镜像恒等要不要付静态学费)
  ② 王相对 32 维值不值(foldkr96 同速 / foldkr / fold160 容量对照)
  ③ 去增广后配方要不要改(只在 foldkr96 上扫 4 档,1 粒种子,选配方不选臂)
canon(哈希)本地已有 S1 一臂(val 0.01236),不再花云机时。
"""
import subprocess, sys
SEEDS = [20261217, 7, 42]
G = (0, 14, 3e-5, 2.5e-3)          # fork_weight, epochs, wd, lr —— v1 赢家配方
def arms(*names): return [(a, s) + G for a in names for s in SEEDS]
GROUPS = {
 'g1': arms('raw', 'fold'),
 'g2': arms('align', 'foldkr96'),
 'g3': arms('foldkr', 'fold160'),
 'g4': arms('alignkr96'),
 'g5': [('foldkr96', 20261217, 0, ep, wd, 2.5e-3)
        for ep, wd in ((8, 3e-5), (14, 1e-3), (14, 1e-2), (20, 5e-2))],
 # 第二阶段:分叉数据(标签回来、fork-features.npz 备齐后才跑;臂/配方按第一阶段
 # 结果改写死并重新登记,这里先留默认主候选,别直接盲跑)
 'f1': [('fold160',s,0,8,3e-5,2.5e-3) for s in SEEDS]+[('foldkr96',s,0,8,3e-5,2.5e-3) for s in SEEDS[1:]]+[('fold160',s,0,14,3e-5,1e-3) for s in SEEDS],
 'f2': [('fold160',s,fw,8,3e-5,2.5e-3) for fw in (4,12) for s in SEEDS],
 'f3': [('fold160',s,1,8,3e-5,2.5e-3) for s in SEEDS]+[('foldkr96',s,4,8,3e-5,2.5e-3) for s in SEEDS],
 'f4': [('raw',s,4,14,3e-5,2.5e-3) for s in SEEDS]+[('foldkr96',s,12,8,3e-5,2.5e-3) for s in SEEDS],
 'h1': [('fold',s,fw,8,3e-5,2.5e-3) for fw in (0,1) for s in SEEDS],
 'h2': [('fold',s,fw,8,3e-5,2.5e-3) for fw in (4,12) for s in SEEDS],
 'h3': [('foldkr96',s,1,8,3e-5,2.5e-3) for s in SEEDS]+[('alignkr96',s,4,8,3e-5,2.5e-3) for s in SEEDS],
}
g = sys.argv[1]
for arm, seed, fw, ep, wd, lr in GROUPS[g]:
    name = f"{arm}-fw{fw:g}-e{ep}-wd{wd:g}-lr{lr:g}-s{seed}"
    print('===', name, flush=True)
    subprocess.run([sys.executable, '-u', 'train_v2.py', '--arm', arm, '--seed', str(seed),
      '--fork-weight', str(fw), '--epochs', str(ep), '--wd', str(wd), '--lr', str(lr),
      '--threads', '4', '--out', f'runs/{name}'], check=True)
