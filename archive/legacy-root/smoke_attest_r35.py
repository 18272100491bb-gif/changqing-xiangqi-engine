#!/usr/bin/env python3
"""第三十五轮冒烟自证：验明正身机制必须抓住人为注入的错配。

五项断言（本地跑，不需要 Pikafish）：
1. 未登记臂名 → 运行器硬错误中止（exit 3），不回退任何默认配置。
2. 清单里 sha256 被篡改（模拟"登记的与实际跑的不是同一个文件"）
   → 拒赛（exit 4）。
3. 清单里指纹节点被篡改（模拟口径事故：登记 depth 与行为不符）
   → 拒赛（exit 5）。
4. 正确清单 → attest 通过（exit 0）。
5. 裁决层：aggregate_r35.validate_game 必须对 (a) kwargs 与清单不符
   的棋谱、(b) 有限深度臂 completed_depth 超限的棋谱报错（INVALID 料）。
全过才打印 SMOKE PASS。
"""
import copy, json, os, subprocess, sys, tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable


def run_attest(manifest_path, arm):
    env = dict(os.environ, MODE='attest', ARM=arm, MANIFEST=manifest_path)
    p = subprocess.run([PY, os.path.join(BASE, 'run_match_r35.py')],
                       env=env, capture_output=True, text=True, cwd=BASE)
    return p.returncode, (p.stdout + p.stderr)


def main():
    manifest = json.load(open(os.path.join(BASE, 'match_manifest_r35.json')))
    ok = []

    rc, out = run_attest('match_manifest_r35.json', 'GHOST')
    ok.append(('1 unregistered arm hard-errors (exit 3)', rc == 3))
    print(out.strip().splitlines()[-1] if out.strip() else '')

    with tempfile.TemporaryDirectory() as td:
        bad = copy.deepcopy(manifest)
        bad['arms']['A6']['engine_file_sha256'] = '0' * 64
        p1 = os.path.join(td, 'bad_sha.json')
        json.dump(bad, open(p1, 'w'))
        rc, out = run_attest(p1, 'A6')
        ok.append(('2 tampered sha256 refused (exit 4)', rc == 4))
        print(out.strip().splitlines()[-1] if out.strip() else '')

        bad2 = copy.deepcopy(manifest)
        bad2['arms']['A6']['fingerprint']['nodes'][0] += 1
        p2 = os.path.join(td, 'bad_fp.json')
        json.dump(bad2, open(p2, 'w'))
        rc, out = run_attest(p2, 'A6')
        ok.append(('3 tampered fingerprint refused (exit 5)', rc == 5))
        print(out.strip().splitlines()[-1] if out.strip() else '')

    rc, out = run_attest('match_manifest_r35.json', 'A6')
    ok.append(('4 correct manifest attests (exit 0)', rc == 0))
    print(out.strip().splitlines()[-1] if out.strip() else '')

    sys.path.insert(0, BASE)
    import aggregate_r35 as agg
    spec = manifest['arms']['A6']
    good_rep = {'arm': 'A6', 'engine_module': spec['engine_module'],
                'engine_file_sha256': spec['engine_file_sha256'],
                'kwargs': spec['kwargs'], 'fingerprint_nodes': [0, 0, 0]}

    def mk_game(rep, depth_done):
        return {'game_index': 0, 'our_color': 'red',
                'manifest_id': manifest['match_id'], 'arm_report': rep,
                'result': 'draw',
                'log': [{'ply': 2, 'side': 'r',
                         'telemetry': {'completed_depth': depth_done,
                                       'seconds': 1.0, 'nodes': 10,
                                       'book': False}}]}

    bad_rep = copy.deepcopy(good_rep)
    bad_rep['kwargs'] = dict(spec['kwargs'], time_limit=4.0)
    pa = agg.validate_game(mk_game(bad_rep, 6), manifest)
    ok.append(('5a verdict flags kwargs mismatch', len(pa) > 0))

    capped = copy.deepcopy(manifest)
    capped['arms']['A6']['kwargs']['depth'] = 6
    pb = agg.validate_game(mk_game(good_rep, 7), capped)
    ok.append(('5b verdict flags depth over cap', len(pb) > 0))

    pc = agg.validate_game(mk_game(good_rep, 42), manifest)
    ok.append(('5c uncapped arm telemetry accepted', len(pc) == 0))

    for name, passed in ok:
        print(('PASS ' if passed else 'FAIL ') + name)
    if all(p for _, p in ok):
        print('SMOKE PASS')
    else:
        sys.exit(1)


if __name__ == '__main__':
    main()
