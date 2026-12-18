#!/usr/bin/env python3
"""CI 分片标注分叉 FEN(深度10,协议同 v1)。用法 ci_label_shard.py <shard> <total>"""
import json, os, sys
from multiprocessing import Pool
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import prep_fork

def main():
    shard, total = int(sys.argv[1]), int(sys.argv[2])
    fens = json.load(open('fork-fens-to-label.json'))[shard::total]
    print('shard', shard, 'n', len(fens), 'pf', prep_fork.PF, flush=True)
    chunks = [fens[i::4] for i in range(4)]
    with Pool(4) as p:
        out = {}
        for part in p.imap_unordered(prep_fork.label_batch, chunks):
            out.update(part); print('done', len(out), flush=True)
    json.dump(out, open(f'fork-labels-shard{shard}.json', 'w'))
    print('wrote', len(out))

if __name__ == '__main__':
    main()
