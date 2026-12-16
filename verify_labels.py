#!/usr/bin/env python3
"""CircleCI 标注线验签：把本机新打的标签与仓库内 Actions 存档标签逐条比对。

用法: python3 verify_labels.py <新标签.json> <参考标签.json>
比对字段（按 FEN 对齐）：best16/depth16/type16/value16/cp_red16，
参考中有 depth20 复核者另比 best20/depth20/type20/value20/cp_red20。
任一不一致 → 逐条打印并 exit 1（验签不过，标注线不放行）。
口径背景：参考标签为第三十二轮 Actions 以 label_calib.py 同协议
（Pikafish depth16、Threads=1、Hash=128、mate 或 |cp|>=1200 时
depth20 复核）产出，存档于 pikafish-training/calib-r32-labels/，
本仓库 label-ref-cci.json 为其前 60 局面摘录。
"""
import json, sys

FIELDS16 = ('best16', 'depth16', 'type16', 'value16', 'cp_red16')
FIELDS20 = ('best20', 'depth20', 'type20', 'value20', 'cp_red20')


def main():
    new = {r['fen']: r for r in json.load(open(sys.argv[1]))}
    ref = {r['fen']: r for r in json.load(open(sys.argv[2]))}
    bad = 0
    for fen, r in ref.items():
        n = new.get(fen)
        if n is None:
            print(f'MISSING in new labels: {fen}')
            bad += 1
            continue
        for f in FIELDS16 + (FIELDS20 if 'cp_red20' in r else ()):
            if n.get(f) != r.get(f):
                print(f'MISMATCH {fen} field {f}: new={n.get(f)!r} '
                      f'ref={r.get(f)!r}')
                bad += 1
    print(f'verified {len(ref)} positions, {bad} mismatches')
    if bad or len(new) < len(ref):
        print('VERIFY FAILED: labeling line NOT cleared')
        sys.exit(1)
    print('VERIFY OK: labels identical to Actions reference')


if __name__ == '__main__':
    main()
