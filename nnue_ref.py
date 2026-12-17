#!/usr/bin/env python3
"""小网络权重文件读写 + Python 参考推理（与 nnue.c 同语义，独立实现）。

参考实现故意不抄 C 的循环形状：特征列表先显式列出来，再用 numpy
做累加和矩阵乘。两边同错一个特征编号的概率比逐行翻译低得多，
对拍才有意义。float32 全程，和 C 一样。

权重文件：NET_SPEC 的 CQNN1，32 字节头 + 小端 float32，块序
  ft_w [1260,128] ft_b [128] l1_w [32,256] l1_b [32]
  l2_w [32,32] l2_b [32] out_w [32] out_b [1]
语义写死按 NET_SPEC：行棋方在前、黑视角只翻 y、输出行棋方咱分。
"""
import struct

import numpy as np

MAGIC = b'CQNN1\x00\x00\x00'
HDR = struct.Struct('<8s5if')
assert HDR.size == 32
DIMS = (1260, 128, 32, 32)   # n_feat, n_acc, n_l1, n_l2
BLOCKS = [('ft_w', (1260, 128)), ('ft_b', (128,)),
          ('l1_w', (32, 256)), ('l1_b', (32,)),
          ('l2_w', (32, 32)), ('l2_b', (32,)),
          ('out_w', (32,)), ('out_b', (1,))]


def write_weights(path, w, out_scale=1120.0):
    with open(path, 'wb') as f:
        f.write(HDR.pack(MAGIC, 1, *DIMS, float(out_scale)))
        for name, shape in BLOCKS:
            a = np.asarray(w[name], dtype='<f4')
            if a.shape != shape:
                raise ValueError(f'{name}: shape {a.shape} != {shape}')
            if not np.isfinite(a).all():
                raise ValueError(f'{name}: non-finite weights')
            f.write(np.ascontiguousarray(a).tobytes())


def read_weights(path):
    raw = open(path, 'rb').read()
    magic, ver, nf, na, n1, n2, scale = HDR.unpack(raw[:32])
    if magic != MAGIC or ver != 1 or (nf, na, n1, n2) != DIMS:
        raise ValueError(f'bad header in {path}: {magic} v{ver} '
                         f'{(nf, na, n1, n2)}')
    hdr = {'out_scale': scale, 'bytes': len(raw)}
    w, off = {}, 32
    for name, shape in BLOCKS:
        n = int(np.prod(shape))
        w[name] = np.frombuffer(raw, '<f4', n, off).reshape(shape).copy()
        off += 4 * n
    if off != len(raw):
        raise ValueError(f'{path}: {len(raw) - off} trailing bytes')
    return hdr, w


def sq_black(i):
    return (9 - i // 9) * 9 + i % 9   # NET_SPEC: 只翻 y


def features(board):
    """board: 长度 90，-1 空，0..13=RNBAKCP rnbakcp。
    返回 (红视角特征表, 黑视角特征表)。"""
    red, black = [], []
    for i, p in enumerate(board):
        if p < 0:
            continue
        t, is_red = p % 7, p < 7
        red.append(((0 if is_red else 1) * 7 + t) * 90 + i)
        black.append(((1 if is_red else 0) * 7 + t) * 90
                     + sq_black(i))
    return red, black


def eval_ref(hdr, w, board, stm):
    """红方视角咱分（float，未取整未夹）。stm 0 红 1 黑。"""
    fr, fb = features(board)
    accs = []
    for feats in (fr, fb):
        acc = w['ft_b'].astype(np.float32).copy()
        if feats:
            acc += w['ft_w'][feats].sum(axis=0, dtype=np.float32)
        accs.append(np.clip(acc, 0.0, 1.0))
    first = stm   # 行棋方在前
    x = np.concatenate([accs[first], accs[first ^ 1]])
    h1 = np.clip(w['l1_w'] @ x + w['l1_b'], 0.0, 1.0)
    h2 = np.clip(w['l2_w'] @ h1 + w['l2_b'], 0.0, 1.0)
    raw = float(w['out_w'] @ h2 + w['out_b'][0])
    s = raw * hdr['out_scale']
    if stm == 1:   # raw 是行棋方视角
        s = -s
    return s


def placeholder_weights(seed=20261241):
    """占位权重：不是纯噪声，按真实训练量级造——FT 每行小随机，
    累加 32 个子后量级 ~0.5，别让 ClippedReLU 全饱和或全死，
    不然对拍和速度测的都是退化网络。另给子力一个真信号：
    FT 第 0 维编码己方子力、输出链把它读出来，这样占位引擎
    至少会吃子，冒烟对局不至于满盘乱走判不出管线问题。
    占位就是占位，它的棋力数字不许引用。"""
    rng = np.random.default_rng(seed)
    w = {}
    w['ft_w'] = rng.normal(0, 0.08, (1260, 128)).astype(np.float32)
    w['ft_b'] = rng.normal(0, 0.05, 128).astype(np.float32)
    w['l1_w'] = rng.normal(0, 0.12, (32, 256)).astype(np.float32)
    w['l1_b'] = rng.normal(0, 0.05, 32).astype(np.float32)
    w['l2_w'] = rng.normal(0, 0.25, (32, 32)).astype(np.float32)
    w['l2_b'] = rng.normal(0, 0.05, 32).astype(np.float32)
    w['out_w'] = rng.normal(0, 0.4, 32).astype(np.float32)
    w['out_b'] = np.zeros(1, np.float32)
    # 子力信号通道：FT dim0 = 己方子力/9000 - 对方子力/9000（约 0..1），
    # 经 l1[0]（只看前一视角 dim0 正向、后一视角 dim0 反向）到 l2[0]
    # 再到输出。ClippedReLU 吃不下负数，所以 FT dim0 偏置抬到 0.5。
    vals = [900, 450, 200, 200, 0, 450, 100]
    w['ft_w'][:, 0] = 0
    for rel in (0, 1):
        for t in range(7):
            rows = slice((rel * 7 + t) * 90, (rel * 7 + t) * 90 + 90)
            w['ft_w'][rows, 0] = (1 if rel == 0 else -1) * vals[t] / 9000.0
    w['ft_b'][0] = 0.5
    w['l1_w'][0, :] = 0; w['l1_w'][0, 0] = 1.0; w['l1_b'][0] = 0.0
    w['l2_w'][0, :] = 0; w['l2_w'][0, 0] = 1.0; w['l2_b'][0] = 0.0
    w['out_w'][0] = 9000.0 / 1000.0   # out_scale=1000 时还原咱分量级
    w['out_b'][0] = -4.5              # 抵掉 0.5 偏置
    return w


if __name__ == '__main__':
    import sys
    path = sys.argv[1] if len(sys.argv) > 1 else 'nnue_placeholder.bin'
    write_weights(path, placeholder_weights(), out_scale=1120.0)
    hdr, w = read_weights(path)
    start = [-1] * 90
    back = [0, 1, 2, 3, 4, 3, 2, 1, 0]
    for x, t in enumerate(back):
        start[x] = t + 7; start[81 + x] = t
    start[19] = start[25] = 12; start[64] = start[70] = 5
    for x in (0, 2, 4, 6, 8):
        start[27 + x] = 13; start[54 + x] = 6
    print(path, hdr)
    print('start red-to-move', round(eval_ref(hdr, w, start, 0), 1),
          'black-to-move', round(eval_ref(hdr, w, start, 1), 1))
