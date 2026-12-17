#!/usr/bin/env python3
"""第四十轮试点质检准备：合并全部深度 10 标签，随机抽 200 条
写成深度 16 复标的输入文件（label_calib.py 入参格式）。

合并来源：
- label-pilot/labels10k/calib-labels-pilot10k-shard*.json（A 段，随分支提交）
- calib-labels-pilotrest-shard*.json（B 段，workspace 挂载到仓库根）
抽样种子固定 20261242，结果可复现。合并后全集另存
label-pilot/labels-all-depth10.json 供汇编下载。
"""
import glob, json, os, random, sys

BASE = os.path.dirname(os.path.abspath(__file__))
SEED = 20261242
N = 200


def atomic_dump(obj, fn):
    tmp = fn + f'.tmp{os.getpid()}'
    with open(tmp, 'w') as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, fn)


def main():
    files = sorted(glob.glob(os.path.join(
        BASE, 'label-pilot', 'labels10k', 'calib-labels-pilot10k-shard*.json')))
    files += sorted(glob.glob(os.path.join(
        BASE, 'calib-labels-pilotrest-shard*.json')))
    if not files:
        print('no label files found', flush=True)
        sys.exit(1)
    merged, seen = [], set()
    for fn in files:
        for r in json.load(open(fn)):
            if r['fen'] in seen:
                print('DUP fen across shards:', r['fen'], flush=True)
                sys.exit(2)
            seen.add(r['fen'])
            merged.append(r)
    print(f'merged {len(merged)} labels from {len(files)} files', flush=True)
    outdir = os.path.join(BASE, 'label-pilot')
    atomic_dump(merged, os.path.join(outdir, 'labels-all-depth10.json'))
    sample = random.Random(SEED).sample(merged, N)
    pos = [{'fen': r['fen'], 'side': r['side'], 'phase': r['phase'],
            'total_big': r['total_big'], 'ply': r['ply']} for r in sample]
    atomic_dump(pos, os.path.join(outdir, 'recheck-positions.json'))
    print(f'recheck sample {len(pos)} seed {SEED}', flush=True)


if __name__ == '__main__':
    main()
