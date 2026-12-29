#!/usr/bin/env python3
"""r45 参赛版一键复现（restart/r45-pinned 分支）。

一条命令：python3 run_pinned.py
  1) 编译 _csearch.so（缺失或源码更新时，gcc -O3 -shared -fPIC
     csearch.c eval_c.c，与 cengine 文档串同口径）；
  2) 验明正身：清单 NEW 臂 extra_files_sha256 全部文件 + cengine.py
     对 pinned-lock.json 的哈希，任一不符拒绝运行；
  3) 配置回读：Engine(**NEW kwargs) 逐项 getattr 必须与清单一致；
  4) 行为指纹：清单 4 个局面 depth=5、关书，节点数必须逐项等于
     清单 fingerprint.nodes。

冒烟：python3 run_pinned.py --smoke pinned-positions.json --out out.json
  对局面集逐个以参赛配置（NEW kwargs 原样、含双书）搜索，记录
  最佳着法（uci）/分数/节点数/完成深度。每个局面新建 Engine，
  与比赛运行器 attest 探针同口径，无跨局状态。

参赛口径来源：match_manifest_h2h.json（match_id r44-nextnet-h2h）
NEW 臂，与 master:round44-nextnet/manifest-h2h.json 内容一致
（kwargs/fingerprint/extra_files 三项逐字相等，已核）。
"""
import hashlib, json, os, subprocess, sys

BASE = os.path.dirname(os.path.abspath(__file__))
MANIFEST_PATH = os.path.join(BASE, 'match_manifest_h2h.json')
LOCK_PATH = os.path.join(BASE, 'pinned-lock.json')
ARM = 'NEW'

with open(MANIFEST_PATH) as f:
    MANIFEST = json.load(f)
SPEC = MANIFEST['arms'][ARM]
with open(LOCK_PATH) as f:
    LOCK = json.load(f)


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def ensure_build():
    so = os.path.join(BASE, '_csearch.so')
    srcs = [os.path.join(BASE, s) for s in ('csearch.c', 'eval_c.c',
                                             'cboard.c', 'nnue.c')]
    if os.path.exists(so) and all(os.path.getmtime(so) >= os.path.getmtime(s)
                                  for s in srcs):
        return
    cmd = ['gcc', '-O3', '-shared', '-fPIC', '-o', so,
           os.path.join(BASE, 'csearch.c'), os.path.join(BASE, 'eval_c.c'),
           '-I', BASE]
    print('BUILD:', ' '.join(cmd), flush=True)
    subprocess.run(cmd, check=True)


def attest():
    for rel, want in SPEC['extra_files_sha256'].items():
        got = sha256_of(os.path.join(BASE, rel))
        if got != want:
            print(f'ATTEST FAIL: sha256 of {rel} is {got}, manifest says '
                  f'{want}. Refusing.', flush=True)
            sys.exit(4)
    got = sha256_of(os.path.join(BASE, 'cengine.py'))
    if got != LOCK['cengine.py_sha256']:
        print(f'ATTEST FAIL: sha256 of cengine.py is {got}, lock says '
              f'{LOCK["cengine.py_sha256"]}. Refusing.', flush=True)
        sys.exit(4)
    import cengine as ev
    eng = ev.Engine(**SPEC['kwargs'])
    readback = {k: getattr(eng, k, '<missing>') for k in SPEC['kwargs']}
    if readback != SPEC['kwargs']:
        print(f'ATTEST FAIL: config readback {readback} != manifest kwargs '
              f'{SPEC["kwargs"]}. Refusing.', flush=True)
        sys.exit(4)
    fp = SPEC['fingerprint']
    nodes = []
    for fen in fp['positions']:
        board, turn = ev.parse_fen(fen)
        probe = dict(SPEC['kwargs'])
        probe.update(depth=fp['depth'], time_limit=None, mate_scan=False,
                     use_book=False, black_book=False, black_book_path=None,
                     red_book=False)
        e = ev.Engine(**probe)
        e.best_move(board, turn)
        nodes.append(e.last_stats['nodes'])
    if nodes != fp['nodes']:
        print(f'ATTEST FAIL: fingerprint nodes {nodes} != manifest '
              f'{fp["nodes"]}. Refusing.', flush=True)
        sys.exit(5)
    print(f'ATTESTED [{ARM}] fingerprint nodes {nodes} == manifest; '
          f'{len(SPEC["extra_files_sha256"])} files + cengine.py sha256 OK; '
          f'config readback OK', flush=True)
    return ev


def smoke(ev, positions_path, out_path):
    with open(positions_path) as f:
        positions = json.load(f)
    rows = []
    for i, p in enumerate(positions):
        board, turn = ev.parse_fen(p['fen'])
        eng = ev.Engine(**SPEC['kwargs'])
        move, score = eng.best_move(board, turn)
        st = eng.last_stats
        row = {'fen': p['fen'], 'side': p['side'],
               'move': ev.move_to_uci(move), 'score': score,
               'nodes': st['nodes'], 'depth': st['completed_depth']}
        rows.append(row)
        print(f'[{i + 1}/{len(positions)}] {p["fen"][:24]}... -> '
              f'{row["move"]} score={score} nodes={st["nodes"]}',
              flush=True)
    with open(out_path, 'w') as f:
        json.dump(rows, f, ensure_ascii=False, indent=1)
    print(f'SMOKE WROTE {out_path} ({len(rows)} positions)', flush=True)
    return rows


def main():
    ensure_build()
    ev = attest()
    args = sys.argv[1:]
    if '--smoke' in args:
        i = args.index('--smoke')
        positions_path = args[i + 1]
        out_path = 'smoke-out.json'
        if '--out' in args:
            out_path = args[args.index('--out') + 1]
        smoke(ev, positions_path, out_path)
    else:
        print('PINNED OK: python3 run_pinned.py --smoke '
              'pinned-positions.json --out out.json', flush=True)


if __name__ == '__main__':
    main()
