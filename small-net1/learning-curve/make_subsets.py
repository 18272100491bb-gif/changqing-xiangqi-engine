#!/usr/bin/env python3
"""Learning curve subsets: nested, by game, stratified by src.

Selection uses ONLY split/src/game row counts (no labels). Within each
src, games get a fixed hash order (seed 20261218); tier = shortest
prefix closest to that src's proportional quota. Same order for both
tiers => 125k games subset of 250k games by construction. Val rows
untouched; holdout is not in train-val.npz at all, and the 610
mirror-collision rows were already dropped in prep_data.py, so any
subset of the train split inherits both protections.
"""
import hashlib, json, os
import numpy as np

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEED = 20261218
TARGETS = {'125k': 125000, '250k': 250000}

d = np.load(os.path.join(BASE, 'train-val.npz'))
split, src, game = d['split'], d['src'], d['game']
tr = split == 0
n_full = int(tr.sum())
assert n_full == 459216, n_full

# fixed game order per src
order = {}
for s in range(3):
    g, c = np.unique(game[tr & (src == s)], return_counts=True)
    h = [hashlib.sha256(f"lc-r41|{SEED}|{s}|{int(x)}".encode()).hexdigest() for x in g]
    idx = np.argsort(h)
    order[s] = [(int(g[i]), int(c[i])) for i in idx]

tiers = {}
for name, target in TARGETS.items():
    chosen = {}
    for s in range(3):
        quota = target * sum(c for _, c in order[s]) / n_full
        cum, best = 0, (1e18, 0)
        for k, (_, c) in enumerate(order[s], 1):
            cum += c
            if abs(cum - quota) < best[0]:
                best = (abs(cum - quota), k)
        chosen[s] = [g for g, _ in order[s][:best[1]]]
    tiers[name] = chosen

# nesting + disjointness checks
for s in range(3):
    assert set(tiers['125k'][s]) <= set(tiers['250k'][s])
val_games = {(int(a), int(b)) for a, b in zip(src[split == 1], game[split == 1])}
for name in tiers:
    gs = {(s, g) for s in range(3) for g in tiers[name][s]}
    assert not (gs & val_games)

def stats(mask):
    return dict(
        n=int(mask.sum()),
        games=len({(int(a), int(b)) for a, b in zip(src[mask], game[mask])}),
        by_src={str(s): int((mask & (src == s)).sum()) for s in range(3)},
        src_share={str(s): round(float((mask & (src == s)).sum() / mask.sum()), 4) for s in range(3)},
        by_flag={str(f): int((mask & (d['flag'] == f)).sum()) for f in range(3)},
        by_phase={str(p): int((mask & (d['phase'] == p)).sum()) for p in range(3)},
    )

out = dict(seed=SEED, targets=TARGETS, n_full=n_full,
           games={name: {str(s): tiers[name][s] for s in range(3)} for name in tiers},
           stats={})
masks = {}
for name in tiers:
    m = np.zeros(len(split), bool)
    for s in range(3):
        m |= tr & (src == s) & np.isin(game, tiers[name][s])
    masks[name] = m
    out['stats'][name] = stats(m)
assert not (masks['125k'] & ~masks['250k']).any()
assert not (masks['250k'] & ~tr).any()
out['stats']['full'] = stats(tr)
json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'lc-subsets.json'), 'w'), indent=1)
print(json.dumps(out['stats'], indent=1))
