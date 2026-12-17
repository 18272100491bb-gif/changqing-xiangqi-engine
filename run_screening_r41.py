#!/usr/bin/env python3
"""r41 合理带第二步第一段 · 筛选分片运行器（判据见 prereg-r41.md）。

一个分片 = 一个候选：PAT/CTL × 32 个配对种子，从候选局面下首手 +
其后 10 个半步（我方 5 手、对方 5 手），再把窗口局面（候选局面、
首手后、其后每半步后，共 12 个/局）去重做 d16 干净协议扫分。
两臂放同一分片同一台机，节点预算本来就确定性，同机只是省得解释。

种子：SEED_BASE + 候选号*1000 + 局号，两臂同种子（rng 都在候选
局面处起流）。CTL 首手自由选，逐局记 first_move，分析端核对是否
复现 played。

环境：CAND_INDEX（0-13）、CANDIDATES（默认 candidates14-r41.json，
与 band-step1/candidates14-classified.json 同内容）、OUT_DIR、
NSEEDS=32、POOL_SIZE、ENGINE_REPO、PIKAFISH（后两个见 from_position.py）。
产物：OUT_DIR/screening-cand{NN}.json（逐局记录 + 扫分表 + 验明正身报告）。
"""
import json, os, time
from multiprocessing import Pool

import from_position as fp

HERE = os.path.dirname(os.path.abspath(__file__))
CAND_INDEX = int(os.environ['CAND_INDEX'])
NSEEDS = int(os.environ.get('NSEEDS', '32'))
SEED_BASE = int(os.environ.get('SEED_BASE', '2026124100'))
OUT_DIR = os.environ.get('OUT_DIR', os.path.join(HERE, 'screening-out'))
CAND_PATH = os.environ.get('CANDIDATES',
                           os.path.join(HERE, 'candidates14-r41.json'))
CAND = json.load(open(CAND_PATH))[CAND_INDEX]


def play_task(arg):
    arm, i = arg
    seed = SEED_BASE + CAND_INDEX * 1000 + i
    g = fp.play_from_path(
        CAND['path'], our_color=CAND['engine_color'], seed=seed,
        forced_first=CAND['best_d30'] if arm == 'PAT' else None,
        plies_after_first=10, temp=70.0, multipv=8, opp_depth=10,
        expect_fen=CAND['fen'])
    g.update({'cand_index': CAND_INDEX, 'arm': arm, 'pair_index': i,
              'first_move': g['new_moves'][0] if g['new_moves'] else None,
              'window_fens': [fp.fen_after(g['moves'][:len(g['path']) + k])
                              for k in range(len(g['new_moves']) + 1)]})
    print(f"cand{CAND_INDEX} {arm} #{i} seed{seed} first={g['first_move']} "
          f"{' '.join(g['new_moves'])} {g['result']} {g['seconds']}s",
          flush=True)
    return g


if __name__ == '__main__':
    t0 = time.time()
    report = fp.attest_engine()
    os.makedirs(OUT_DIR, exist_ok=True)
    tasks = [(arm, i) for i in range(NSEEDS) for arm in ('CTL', 'PAT')]
    with Pool(int(os.environ.get('POOL_SIZE', '4'))) as pool:
        games = pool.map(play_task, tasks)
        games.sort(key=lambda g: (g['pair_index'], g['arm']))
        fens = [f for g in games for f in g['window_fens']]
        print(f"cand{CAND_INDEX}: {len(games)} games, {len(fens)} raw fens, "
              f"{len(set(fens))} unique; scanning d16", flush=True)
        scans = fp.scan_fens_d16(fens, pool=pool)
    out = {'cand_index': CAND_INDEX, 'candidate': CAND,
           'nseeds': NSEEDS, 'seed_base': SEED_BASE,
           'opponent': {'temp': 70.0, 'multipv': 8, 'depth': 10},
           'plies_after_first': 10, 'arm_report': report,
           'games': games, 'scans_d16': scans,
           'ctl_first_moves': sorted({g['first_move'] for g in games
                                      if g['arm'] == 'CTL'}),
           'seconds': round(time.time() - t0, 1)}
    fn = os.path.join(OUT_DIR, f'screening-cand{CAND_INDEX:02d}.json')
    with open(fn, 'w') as f:
        json.dump(out, f, ensure_ascii=False)
    inc = [g for g in games if not g['complete']]
    print(f"DONE cand{CAND_INDEX} {len(games)}局 CTL首手={out['ctl_first_moves']} "
          f"(played={CAND['played']}) 未下满={len(inc)} 扫分={len(scans)} "
          f"{out['seconds']}s -> {fn}", flush=True)
