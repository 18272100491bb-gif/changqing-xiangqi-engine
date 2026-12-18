#!/usr/bin/env python3
"""合并云上分片:皮卡鱼评估 checkpoint + 根层遥测回放 JSONL -> results/。

对账是硬的,不是打印好看:
- 评估分片拼起来必须恰好等于 games/ 里的 1,400 局,缺局/重局直接报错;
- 各片 eval-cache 同一 FEN 出现不同评估 = 机器不确定性,数出来并报错
  (深度16单线程清哈希,本该逐字一致;真出现要停下来查,不能挑一个用);
- 遥测按 (局, ply) 并进 moves_all,1800 档每一手必须有,2000 档明确
  记 None(没回放,只有棋谱四项 telemetry)。

汇总里多算一节 stop_type:停表形状 vs 失误率(1800 非书着)。固定节点
6,049,792/手,不是固定时间——形状由局面复杂度决定,差异里混着难度,
所以同时给全样本和"走子前>=-200cp"子集,别拿一张表当因果。

用法:
  python3 merge_shards.py --eval-dirs 'cloud-out/eval-*' \
      --telemetry 'cloud-out/telemetry-*.jsonl' --out results \
      --meta-note 'CircleCI #NNN ...'
"""
import argparse, collections, glob, json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from analyze_root_recheck import load_games, write_results, _pct, TP_ELIGIBLE_CP

def stop_type_summary(results):
    rows = []
    for r in results:
        if r['elo'] != 1800: continue
        for m in r['moves_all']:
            t = m.get('root_telemetry')
            if t and not t['book']:
                rows.append((r, m, t))
    def stats(v):
        ms = [m for _, m, _ in v]
        return {'n': len(ms),
                'mean_loss_cp': round(sum(m['loss_cp'] for m in ms) / len(ms), 1) if ms else None,
                'pct_loss_ge80': _pct(sum(m['loss_cp'] >= 80 for m in ms), len(ms)),
                'pct_loss_ge200': _pct(sum(m['loss_cp'] >= 200 for m in ms), len(ms)),
                'pct_played_best': _pct(sum(m['played_is_best'] for m in ms), len(ms)),
                'median_completed_depth': sorted(t['completed_depth'] for _, _, t in v)[len(v)//2] if v else None}
    def by(v, keyfn):
        g = collections.defaultdict(list)
        for x in v: g[keyfn(x)].append(x)
        return {str(k): stats(g[k]) for k in sorted(g, key=str)}
    elig = [x for x in rows if x[1]['before_cp_our'] >= TP_ELIGIBLE_CP]
    def drop_bucket(x):
        t = x[2]
        if t['stop_type'] != 'salvaged_partial': return t['stop_type']
        d = t.get('pv_score_drop')
        if d is None: return 'salvaged_no_prev'
        return ('salvaged_pvdrop_ge300' if d >= 300 else
                'salvaged_pvdrop_150_300' if d >= 150 else
                'salvaged_pvdrop_0_150' if d >= 0 else 'salvaged_pv_improved')
    return {
        'note': '1800非书着;固定节点6049792/手非固定时间,形状混局面难度,差异不当因果。'
                '根层无渴望窗,fail-low等价读数=半截层PV掉分(pv_score_drop咱分)。',
        'n_moves': len(rows),
        'replay_mismatch': sum(not t['replay_matches_played'] for _, _, t in rows),
        'recorded_mismatch': sum(not t['recorded_matches'] for _, _, t in rows),
        'by_stop_type_all': by(rows, lambda x: x[2]['stop_type']),
        'by_stop_type_eligible': by(elig, lambda x: x[2]['stop_type']),
        'by_pv_drop_eligible': by(elig, drop_bucket),
        'by_pv_drop_all': by(rows, drop_bucket),
        'salvaged_searched_frac_eligible': by(
            [x for x in elig if x[2]['stop_type'] == 'salvaged_partial'],
            lambda x: ('searched_1' if x[2]['last_iter_searched'] == 1 else
                       'searched_2_3' if x[2]['last_iter_searched'] <= 3 else
                       'searched_4_8' if x[2]['last_iter_searched'] <= 8 else 'searched_9p')),
        'by_stop_type_phase_eligible': by(elig, lambda x: f"{x[1]['phase']}/{x[2]['stop_type']}"),
    }

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--eval-dirs', required=True, help='glob,每片一个目录(checkpoint.json+eval-cache.json)')
    ap.add_argument('--telemetry', default=None, help='glob,遥测 JSONL')
    ap.add_argument('--out', default=os.path.join(HERE, 'results'))
    ap.add_argument('--meta-note', default='')
    a = ap.parse_args()

    expected = {m['key'] for m, _ in load_games(['circleci', 'github', 'gitlab'])}
    results, cache, conflicts, shard_meta = [], {}, 0, []
    dirs = sorted(d for d in glob.glob(a.eval_dirs) if os.path.isdir(d))
    assert dirs, f'评估分片目录一个没找到: {a.eval_dirs}'
    for d in dirs:
        ck = json.load(open(os.path.join(d, 'checkpoint.json')))
        results += ck
        for fen, ev in json.load(open(os.path.join(d, 'eval-cache.json'))).items():
            if fen in cache and cache[fen] != ev: conflicts += 1
            cache[fen] = ev
        mp = os.path.join(d, 'analysis-meta.json')
        if os.path.exists(mp): shard_meta.append(json.load(open(mp)))
        print(d, len(ck), '局')
    keys = [r['key'] for r in results]
    dup = [k for k, c in collections.Counter(keys).items() if c > 1]
    missing = expected - set(keys); extra = set(keys) - expected
    print(f'评估:{len(results)} 局,期望 {len(expected)},缺 {len(missing)},'
          f'多 {len(extra)},重 {len(dup)},缓存 {len(cache)} 局面,冲突 {conflicts}')
    assert not (missing or extra or dup), f'局对不上 missing={sorted(missing)[:5]} extra={sorted(extra)[:5]} dup={dup[:5]}'
    assert conflicts == 0, f'{conflicts} 个 FEN 各片评估不一致,停下来查确定性'

    tele = {}
    if a.telemetry:
        for fn in sorted(glob.glob(a.telemetry)):
            for l in open(fn):
                r = json.loads(l)
                k = (r['key'], r['ply'])
                assert k not in tele, f'遥测重复 {k}'
                tele[k] = r['root_telemetry']
    n_tele = n_1800 = 0
    for r in results:
        for m in r['moves_all']:
            m['root_telemetry'] = tele.get((r['key'], m['ply']))
            n_tele += m['root_telemetry'] is not None
            n_1800 += r['elo'] == 1800
    print(f'遥测:{len(tele)} 手,并上 {n_tele},1800 档我方共 {n_1800} 手')
    if a.telemetry:
        assert n_tele == n_1800, '1800 档遥测没齐'
        # loss/draw/opening 里的行是 moves_all 的拷贝(落盘后断了引用),
        # 遥测只保证在 moves_all;下游一律吃 moves_all,报告里写明。

    meta = {'depth': 16, 'games_analyzed': len(results),
            'cache_positions_total': len(cache), 'eval_shards': len(dirs),
            'telemetry_moves': n_tele, 'note': a.meta_note,
            'shard_meta_sample': shard_meta[:1],
            'cropping': '缓存不裁剪:全部1400局我方每手走子前+实走后(红强制首着除外);'
                        '转折点判读按旧口径裁剪前缀。',
            'telemetry_scope': '1800档我方每一手原样回放补根层遥测+根搜索分;'
                               '2000档 root_telemetry=None,只有棋谱四项 telemetry。'
                               '遥测在 moves_all 里,loss/draw 嵌套行是评估时拷贝、不带遥测。',
            'our_eval_warning': 'moves_all.handcrafted_eval_red_before 是退役 v5.16r 手工评估(红方视角,旧尺),'
                                '不是小网络分也不是搜索分;搜索分看 root_telemetry.root_search_score(我方视角咱分)。',
            'budget': '我方固定节点6049792/手(非固定时间);皮卡鱼深度16单线程清哈希逐局面。',
            'finished_at': time.strftime('%FT%TZ', time.gmtime())}
    if tele: meta['_stop_type'] = stop_type_summary(results)
    summary = write_results(results, cache, a.out, meta)
    print(json.dumps({k: summary.get(k) for k in
                      ('coverage', 'draws_repetition', 'forcing',
                       'training_positions', 'stop_type')},
                     ensure_ascii=False, indent=1))

if __name__ == '__main__':
    main()
