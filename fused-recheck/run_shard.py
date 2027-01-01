#!/usr/bin/env python3
"""一片 = 2 个 FEN × 2 臂 × 3 遍 = 12 次搜索，随机交错顺序执行。

顺序由 MASTER_SEED + 片号派生的 RNG 洗牌决定，种子与实际顺序都
写进产物 out-<片号>.json。两臂在同一片（同一台 runner）内交错，
配对计时不受机器差异污染。任一搜索失败整片红，不吞错。
"""
import argparse, json, os, random, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MASTER_SEED = 20270102


def cpu_model():
    try:
        for line in open('/proc/cpuinfo'):
            if line.startswith('model name'):
                return line.split(':', 1)[1].strip()
    except OSError:
        pass
    return ''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('shard', type=int)
    a = ap.parse_args()
    fens = json.loads((ROOT / 'fens12.json').read_text())
    mine = [f for f in fens if f['shard'] == a.shard]
    if len(mine) != 2:
        sys.exit(f'shard {a.shard}: expected 2 FENs, got {len(mine)}')
    items = []
    for f in mine:
        for arm in ('baseline', 'fused'):
            for p in (1, 2, 3):
                items.append({'fen_id': f['id'], 'category': f['category'],
                              'fen': f['fen'], 'side': f['side'],
                              'arm': arm, 'pass': p})
    rng = random.Random(MASTER_SEED + a.shard)
    rng.shuffle(items)
    out = {'shard': a.shard, 'seed': MASTER_SEED + a.shard,
           'cpu_model': cpu_model(), 'nproc': os.cpu_count(),
           'order': [], 'results': []}
    for pos, it in enumerate(items):
        r = subprocess.run([sys.executable, str(ROOT / 'run_search.py'),
                            '--arm', it['arm'], '--fen', it['fen']],
                           capture_output=True, text=True, cwd=str(ROOT))
        if r.returncode != 0:
            print(r.stdout)
            print(r.stderr, file=sys.stderr)
            sys.exit(f"search failed: {it['fen_id']} {it['arm']} pass{it['pass']}")
        res = json.loads(r.stdout.strip().splitlines()[-1])
        rec = {**it, 'order_pos': pos, **res}
        out['order'].append({'fen_id': it['fen_id'], 'arm': it['arm'], 'pass': it['pass']})
        out['results'].append(rec)
        print(f"[{pos + 1}/{len(items)}] {it['fen_id']} {it['arm']} pass{it['pass']} "
              f"nodes={res['nodes']} depth={res['completed_depth']} cpu={res['cpu_s']:.2f}s",
              flush=True)
    (ROOT / f'out-{a.shard}.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(f'shard {a.shard} done')


if __name__ == '__main__':
    main()
