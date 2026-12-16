#!/usr/bin/env python3
"""从 engine_v516r 导出 64 位 Zobrist 表为 C 头文件 zobrist_tables.h。

Python 版用 random.Random(20261215).getrandbits(64) 依
'rnbakcpRNBAKCP' 顺序逐子生成（每子 90 格），最后生成 ZOBRIST_SIDE。
C 侧编码 0..13 = R N B A K C P r n b a k c p；本脚本按编码序查
Python 字典取值，保证两边逐位一致（csearch_check 会对拍全量
zobrist 重算 vs Python zobrist()）。
"""
import os, sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import engine_v516r as ev

CODES = 'RNBAKCP' + 'rnbakcp'


def main():
    lines = ['/* 由 gen_zobrist_tables.py 从 engine_v516r 的 ZOBRIST '
             '导出，勿手改。 */',
             '#ifndef ZOBRIST_TABLES_H', '#define ZOBRIST_TABLES_H',
             '#include <stdint.h>',
             'static const uint64_t ZOB[14][90] = {']
    for ch in CODES:
        vals = ev.ZOBRIST[ch]
        assert len(vals) == 90
        row = ','.join(f'0x{v:016x}ULL' for v in vals)
        lines.append(f'  {{{row}}},')
    lines.append('};')
    lines.append(f'static const uint64_t ZOB_SIDE = '
                 f'0x{ev.ZOBRIST_SIDE:016x}ULL;')
    lines.append('#endif')
    out = os.path.join(BASE, 'zobrist_tables.h')
    with open(out, 'w') as f:
        f.write('\n'.join(lines) + '\n')
    print('wrote', out)


if __name__ == '__main__':
    main()
