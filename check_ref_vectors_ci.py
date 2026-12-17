#!/usr/bin/env python3
"""CI preflight:清单里的权重 vs ref-vectors.json(训练线导出时算的
期望分)。ref-vectors 不在仓库里就硬失败——没对拍过真权重不许开赛。"""
import ctypes, json, os, sys
BASE = os.path.dirname(os.path.abspath(__file__))
man = json.load(open(os.path.join(BASE, 'nnue_screen_manifest.json')))
weights = man['arms']['NN']['kwargs']['nnue_weights']
ref_path = os.path.join(BASE, 'ref-vectors.json')
if not os.path.exists(ref_path):
    sys.exit('ref-vectors.json missing: real weights were never '
             'cross-checked against the training export. Refusing.')
lib = ctypes.CDLL(os.path.join(BASE, '_csearch.so'))
lib.cs_nnue_load.restype = ctypes.c_int; lib.cs_nnue_load.argtypes = [ctypes.c_char_p]
lib.cs_nnue_eval_f.restype = ctypes.c_double
lib.cs_nnue_eval_f.argtypes = [ctypes.c_char_p, ctypes.c_int]
rc = lib.cs_nnue_load(os.path.join(BASE, weights).encode())
assert rc == 0, f'weights refused rc={rc}'
ref = json.load(open(ref_path)); worst = 0
for r in ref:
    c = lib.cs_nnue_eval_f(bytes(v & 0xff for v in r['board']), r['side'])
    d = abs(c - r['score_red']); worst = max(worst, d)
    assert d <= 0.05 + 1e-4 * abs(r['score_red']), (r, c)
print(f'ref-vectors OK: n={len(ref)} worst {worst:.6f}')
