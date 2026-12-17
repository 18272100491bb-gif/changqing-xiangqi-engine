#!/usr/bin/env python3
"""第一个小网络:三批标签合并、泄漏核查、紧凑二进制导出。

口径(主线已定,见 NET_SPEC.md / PREREG.md):
- 只用 filtered=False 的安静局面;三批同权进训练。
- 验收 holdout 只用后两批 holdout;试点 holdout 单列,不进验收。
- 按局隔离沿用各批 split;本脚本核同局/同 FEN 泄漏,另外核左右镜像
  泄漏(镜像增广会把训练局面的镜像送进训练,若它正是某个 holdout
  局面,等于偷看;这类训练局面直接剔除,只用 FEN 不用标签)。
- val 从后两批 train 按局哈希切 ~6%(不用 game%k:开局四式按局号
  轮换,取模切分会把 val 锁死在一种开局上;holdout 正是这个毛病,
  全是 h2e2,报告里写明)。
- 试点对局结果:本地 round40/ 与仓库 pilot 分支都只有局面和标签,
  没有 game-*.json;试点只用纯分数目标(result=NaN)。
导出 train-val.npz(进 CI,不含任何 holdout 行)与 holdout-local.npz
(只留本地,最后验收碰一次)。
"""
import collections, hashlib, json, os, sys
import numpy as np

BASE = os.path.dirname(os.path.abspath(__file__))
R = os.path.expanduser('~/workspace/pikafish-training')
BATCHES = [
    ('pilot', f'{R}/round40/label-pilot/labels-final.json', None),
    ('expand1', f'{R}/round41/label-expand1/labels-final.json', f'{R}/round41/label-expand1/games'),
    ('expand2', f'{R}/round41/label-expand2/labels-final.json', f'{R}/round41/label-expand2/games'),
]
PIECE = {c: i for i, c in enumerate('RNBAKCP')}       # 0..6
PHASE = {'opening': 0, 'middlegame': 1, 'endgame': 2}
FLAG = {'normal': 0, 'extreme': 1, 'mate': 2}
RESULT = {'red_win': 1.0, 'draw': 0.5, 'black_win': 0.0}

def parse_fen(fen):
    """返回 [(sq, code)] sq=y*9+x(y=0 黑底线),code 0..13=RNBAKCP rnbakcp。"""
    rows = fen.split()[0].split('/')
    assert len(rows) == 10, fen
    out = []
    for y, row in enumerate(rows):
        x = 0
        for ch in row:
            if ch.isdigit():
                x += int(ch)
            else:
                code = PIECE[ch.upper()] + (0 if ch.isupper() else 7)
                out.append((y * 9 + x, code)); x += 1
        assert x == 9, fen
    return out

def features(pieces, perspective):
    """perspective 0=红 1=黑。idx=((rel*7)+type)*90+sq_c;黑方视角
    上下翻盘 y_c=9-y(x 不变),使己方底线恒在 y_c=9。"""
    out = []
    for sq, code in pieces:
        red = code < 7; t = code % 7
        rel = 0 if (red == (perspective == 0)) else 1
        y, x = divmod(sq, 9)
        if perspective == 1: y = 9 - y
        out.append(((rel * 7) + t) * 90 + y * 9 + x)
    return sorted(out)

def mirror_fen_key(pieces, side):
    return (side, tuple(sorted(((sq // 9) * 9 + (8 - sq % 9), c) for sq, c in pieces)))

def main():
    rows = []; stats = {}
    for bi, (name, path, games_dir) in enumerate(BATCHES):
        data = json.load(open(path))
        results = {}
        if games_dir:
            for fn in os.listdir(games_dir):
                if fn.startswith('game-') and fn.endswith('.json'):
                    g = json.load(open(os.path.join(games_dir, fn)))
                    results[g['game_index']] = RESULT[g['result']]
        usable = [r for r in data if not r['filtered']]
        # 同局泄漏:全量行(含 filtered)按 split 核
        gtr = {r['game'] for r in data if r['split'] == 'train'}
        gho = {r['game'] for r in data if r['split'] == 'holdout'}
        stats[name] = {'rows': len(data), 'usable': len(usable),
                       'games_train': len(gtr), 'games_holdout': len(gho),
                       'game_overlap': len(gtr & gho),
                       'game_results_found': len(results)}
        assert not (gtr & gho), f'{name} train/holdout 同局!'
        for r in usable:
            flag = r.get('target_flag')
            if flag is None:  # 试点:后两批 assemble.py 同口径自算
                flag = 'mate' if r['type10'] == 'mate' else (
                    'extreme' if abs(r['cp_red10']) >= 1200 else 'normal')
            if games_dir:
                assert r['game'] in results, (name, r['game'])
            rows.append({
                'fen': r['fen'], 'src': bi, 'game': r['game'],
                'split0': r['split'], 'side': 0 if r['side'] == 'r' else 1,
                'phase': PHASE[r['phase']], 'flag': FLAG[flag],
                'cp': int(r['cp_red10']),
                'result': results.get(r['game'], float('nan')),
            })
        print(name, stats[name], flush=True)

    # ---- 泄漏核查(可用行) ----
    for r in rows:
        r['pieces'] = parse_fen(r['fen'])
        assert len(r['pieces']) <= 32
        r['key'] = (r['side'], tuple(sorted(r['pieces'])))
    fens = collections.Counter(r['fen'] for r in rows)
    dup_fen = sum(1 for k, v in fens.items() if v > 1)
    accept = [r for r in rows if r['split0'] == 'holdout' and r['src'] > 0]
    pilot_ho = [r for r in rows if r['split0'] == 'holdout' and r['src'] == 0]
    train_all = [r for r in rows if r['split0'] == 'train']
    ho_keys = {r['key'] for r in accept + pilot_ho}
    exact = sum(1 for r in train_all if r['key'] in ho_keys)
    # 镜像泄漏:训练局面的左右镜像落在任一 holdout 里 -> 剔除该训练行
    mirrored = [r for r in train_all if mirror_fen_key(r['pieces'], r['side']) in ho_keys]
    mir_ids = {id(r) for r in mirrored}
    train_all = [r for r in train_all if id(r) not in mir_ids]
    stats['leakage'] = {'usable_total': len(rows), 'dup_fen_all': dup_fen,
                        'train_exact_in_holdout': exact,
                        'train_mirror_in_holdout_dropped': len(mirrored),
                        'accept_holdout': len(accept), 'pilot_holdout': len(pilot_ho)}
    print('leakage', stats['leakage'], flush=True)
    assert dup_fen == 0 and exact == 0, 'FEN 泄漏,停!'

    # ---- val:后两批 train 按局哈希 ~6% ----
    def is_val(r):
        if r['src'] == 0: return False
        h = int(hashlib.sha256(f"small-net1-val|{r['src']}|{r['game']}".encode()).hexdigest()[:8], 16)
        return h % 100 < 6
    val_games = {(r['src'], r['game']) for r in train_all if is_val(r)}
    for r in train_all:
        r['split'] = 1 if (r['src'], r['game']) in val_games else 0   # 0 train 1 val
    for r in accept: r['split'] = 2
    for r in pilot_ho: r['split'] = 3
    # val/train 同局复核
    assert not ({(r['src'], r['game']) for r in train_all if r['split'] == 0} & val_games)

    def pack(rs, fn):
        n = len(rs)
        fr = np.full((n, 32), 1260, np.int16); fb = np.full((n, 32), 1260, np.int16)
        for i, r in enumerate(rs):
            a = features(r['pieces'], 0); b = features(r['pieces'], 1)
            fr[i, :len(a)] = a; fb[i, :len(b)] = b
        np.savez_compressed(os.path.join(BASE, fn),
            feats_red=fr, feats_black=fb,
            side=np.array([r['side'] for r in rs], np.int8),
            cp_red10=np.array([r['cp'] for r in rs], np.int32),
            result_red=np.array([r['result'] for r in rs], np.float32),
            src=np.array([r['src'] for r in rs], np.int8),
            phase=np.array([r['phase'] for r in rs], np.int8),
            flag=np.array([r['flag'] for r in rs], np.int8),
            split=np.array([r['split'] for r in rs], np.int8),
            game=np.array([r['game'] for r in rs], np.int32))
        return os.path.getsize(os.path.join(BASE, fn))

    s1 = pack(train_all, 'train-val.npz')
    s2 = pack(accept + pilot_ho, 'holdout-local.npz')

    def cnt(rs, k):
        return dict(collections.Counter(str(r[k]) for r in rs))
    stats['final'] = {
        'train': sum(1 for r in train_all if r['split'] == 0),
        'val': sum(1 for r in train_all if r['split'] == 1),
        'val_games': len(val_games),
        'accept_holdout': len(accept), 'pilot_holdout': len(pilot_ho),
        'train_by_src': cnt([r for r in train_all if r['split'] == 0], 'src'),
        'train_by_flag': cnt([r for r in train_all if r['split'] == 0], 'flag'),
        'val_by_flag': cnt([r for r in train_all if r['split'] == 1], 'flag'),
        'accept_by_flag': cnt(accept, 'flag'), 'accept_by_phase': cnt(accept, 'phase'),
        'accept_by_src': cnt(accept, 'src'),
        'pilot_ho_by_flag': cnt(pilot_ho, 'flag'),
        'train_val_npz_bytes': s1, 'holdout_npz_bytes': s2}
    # ---- S 标定(只用后两批 train split=0,不碰 val/holdout)----
    # sigmoid(截断标签分/S) 对对局结果的 log-loss 扫 S,看经验最优落哪。
    tr = [r for r in train_all if r['split'] == 0 and r['src'] > 0]
    cp = np.clip(np.array([r['cp'] for r in tr], float), -1500, 1500)
    res = np.array([r['result'] for r in tr], float)
    sweep = {}
    for S_cp in (200, 250, 300, 350, 400, 450, 500, 600, 800):
        p = np.clip(1 / (1 + np.exp(-cp / S_cp)), 1e-9, 1 - 1e-9)
        sweep[S_cp] = float(-np.mean(res * np.log(p) + (1 - res) * np.log(1 - p)))
    stats['S_sweep_train_logloss_vs_result'] = sweep
    json.dump(stats, open(os.path.join(BASE, 'prep-stats.json'), 'w'), indent=1, ensure_ascii=False)
    print(json.dumps(stats['final'], indent=1)); print('S sweep', sweep)

if __name__ == '__main__':
    main()
