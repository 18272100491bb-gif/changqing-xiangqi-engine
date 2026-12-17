#!/usr/bin/env python3
"""训练线权重 -> NET_SPEC 的 CQNN1 权重文件。

收 .npz（本机没装 torch；训练线在 CI 上导 npz 即可，键名随便，
用 --map 指认）。转换器负责三件训练侧和 C 侧可能对不上的事，
每一件都必须在命令行显式声明，没有「猜一下」：

1. 矩阵方向：PyTorch nn.Linear 的 weight 是 [out, in]，nn.Embedding
   是 [feat, acc]。C 要 ft_w [1260,128]、l1_w [32,256]、l2_w [32,32]。
   形状对不上就报错；--transpose l1_w,l2_w 可显式转置。
2. 特征布局：C 只认规范布局 ((rel*7)+type)*90+sq，红视角原格号。
   已核实训练线 prep_data.features 就是这套（黑视角 y 翻，
   所以默认 --layout canonical 不动行。别的布局要先记档
   再往这加置换，不许临场手改。
3. 语义不进文件:行棋方在前、黑视角只翻 y、ClippedReLU[0,1]、
   输出行棋方咱分,全按 NET_SPEC 写死在 C 里。--out-scale 默认 1120。
   训练线 train.py 自己就导 CQNN1,这个转换器只是只剩 npz 时的备胎。

例：
  nnue_convert.py train.npz nnue_smallnet1.bin \
      --map ft_w=ft.weight,ft_b=ft_bias,l1_w=l1.weight,l1_b=l1.bias,\
l2_w=l2.weight,l2_b=l2.bias,out_w=out.weight,out_b=out.bias \
out_w 形状 [1,32] 会自动压成 [32]（唯一允许的隐式整形，含义无歧义）。
"""
import argparse, sys

import numpy as np

import nnue_ref

p = argparse.ArgumentParser()
p.add_argument('src'); p.add_argument('dst')
p.add_argument('--map', default='')
p.add_argument('--transpose', default='')
p.add_argument('--layout', default='canonical', choices=['canonical'])
p.add_argument('--out-scale', type=float, default=1120.0)
a = p.parse_args()

z = np.load(a.src)
mapping = dict(kv.split('=', 1) for kv in a.map.split(',') if kv)
trans = {s for s in a.transpose.split(',') if s}
w = {}
for name, shape in nnue_ref.BLOCKS:
    key = mapping.get(name, name)
    if key not in z:
        sys.exit(f'{name}: key {key!r} not in {a.src} (has {list(z)})')
    arr = np.asarray(z[key], dtype=np.float32)
    if name in trans:
        arr = arr.T
    if name == 'out_w' and arr.shape == (1, shape[0]):
        arr = arr[0]
    if name == 'out_b' and arr.shape == ():
        arr = arr.reshape(1)
    if arr.shape != shape:
        sys.exit(f'{name} ({key}): shape {arr.shape} != {shape}; '
                 f'if this is a transposed Linear, pass --transpose')
    w[name] = np.ascontiguousarray(arr)
    print(f'{name:6s} <- {key:20s} {arr.shape} '
          f'mean {arr.mean():+.4f} std {arr.std():.4f} '
          f'range [{arr.min():+.3f},{arr.max():+.3f}]')

nnue_ref.write_weights(a.dst, w, out_scale=a.out_scale)
hdr, back = nnue_ref.read_weights(a.dst)
for k in w:
    assert np.array_equal(w[k], back[k]), k
print('wrote', a.dst, hdr, '(readback identical)')
