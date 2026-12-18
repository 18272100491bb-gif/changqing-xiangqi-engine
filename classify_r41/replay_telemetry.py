#!/usr/bin/env python3
"""原样回放 1800 档我方每一手,补回运行器扔掉的根层遥测。

为什么要重跑:天梯棋谱 log 的 telemetry 只有 completed_depth/seconds/
nodes/book 四项——cengine.last_stats 本来有 salvaged/root统计,根搜索分
best_move 也返回了,运行器落盘时砍成四项、分写成 `move, _ =` 扔了
(drift-r41.md 同一发现:log 里 our_eval_red_before 是退役手工评估,
不是网络分,更不是搜索分)。预算判据要量"停表形状 vs 失误率",棋谱里
没有迭代情况,只能靠回放工具(插桩影子记录,引擎本体一字不改,
validate.py 已证三方全等)把每一手原样重搜一遍。

贵不贵:1800 档 1,100 局我方非书着 52,617 手,固定节点 6,049,792/手,
CircleCI 实测约 12.1 秒/手/核,合计约 177 核时。分层抽样省下的钱不值
失误率对照的精度——停表形状里干净停表本来就是少数,抽样后那格先空。
180 片 x 2 进程每片约半小时,全量跑。2000 档不回放(参谋口径至少
1800 全部,2000 的皮卡鱼标签照评,遥测留棋谱四项并在报告标明)。

停表形状口径(先说清一个不存在的东西):根层没有渴望窗,每层 alpha 从
-INF 起,经典的 root fail-low(撞窗下界没解决就停)在这台引擎上不
存在。等价的"没解决就停表"是半截迭代:新一层把上一层 PV 重搜后发现
它大幅掉分,备选着法还没搜完(甚至一手没搜),节点帽到了,半截表被
采纳。所以每手记原始量:stop_type、半截层搜了几手/共几手、PV 在新层
掉多少分(pv_score_drop,咱分)、最佳着换没换、白烧节点占比。阈值不在
这里拍,merge_shards.py 汇总时给几档,下游自己定。

stop_type:
  book             书着,没搜索
  no_abort         最后一层没中止(节点帽前就停了,极少)
  clean_wasted     新一层一手没搜完就撞帽,采纳的是上一整层——
                   决策是干净的,只是白烧了节点
  salvaged_partial 半截层搜完 >=1 手被采纳(tmfix),备选大多没看过

固定节点提醒:天梯是 6,049,792 节点/手,不是固定时间。停在哪种形状
由局面复杂度决定,失误率差异里混着"局面本来就难",读数时别当因果。

用法:
  python3 replay_telemetry.py --shard 0/180 --workers 2 --out telemetry-0.jsonl
  python3 replay_telemetry.py --preflight   # 云上开跑前对账(3手,硬门)
"""
import argparse, json, os, sys, time
from multiprocessing import Pool

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from analyze_root_recheck import load_games, our_ply_indexes

_CTX = {}

def _init(repo):
    from replay_root import Combo
    _CTX['combo'] = Combo(repo=repo)

def slim(base, recorded, played):
    """回放全套结果砍成遥测行:迭代表留,根候选大表不留(转折点线会
    对它关心的局面单独全套回放,68k 手的大表没人吃得动)。"""
    a = base.get('audit')
    row = {
        'book': base['book'], 'nodes': base['nodes'],
        'completed_depth': base['completed_depth'],
        'salvaged': base.get('salvaged'),
        # 根搜索分(我方视角,咱分)。书着时 best_move 返回的是退役手工
        # 评估的红方分,不是搜索分——记 None,别让它冒充。
        'root_search_score': None if base['book'] else base['score'],
        'replay_move': base['move'], 'pv': base.get('pv'),
        'replay_matches_played': base['move'] == played,
        'recorded_matches': bool(recorded) and (
            recorded.get('completed_depth') == base['completed_depth']
            and recorded.get('nodes') == base['nodes']
            and bool(recorded.get('book')) == base['book']),
        'stats': {k: v for k, v in (base.get('stats') or {}).items()
                  if k not in ('lazy_hist',)},
    }
    if base['book'] or not a:
        row['stop_type'] = 'book' if base['book'] else 'no_audit'
        return row
    iters = a['iters']
    last = iters[-1] if iters else None
    prev = iters[-2] if len(iters) > 1 else None
    if not last or not last['aborted']:
        stop = 'no_abort'
    elif last['searched'] == 0:
        stop = 'clean_wasted'
    else:
        stop = 'salvaged_partial'
    rs = a.get('rs') or []
    # 半截层第一手就是上一整层的 PV(ordered 按上层分重排);它在新层
    # 的分跟上层最佳分的差,就是 fail-low 的等价读数
    pv_drop = best_drop = None
    if stop == 'salvaged_partial' and prev and rs:
        pv_drop = prev['best_score'] - rs[0]['score']
        best_drop = prev['best_score'] - last['best_score']
    row.update({
        'stop_type': stop, 'iters': iters,
        'n_legal': a.get('n_legal'), 'rs_depth': a.get('rs_depth'),
        'rs_n': a.get('rs_n'), 'complete_depth': a.get('complete_depth'),
        'pv_score': a.get('pv_score'), 'pick': a.get('pick'),
        'select_ran': a.get('select_ran'),
        'last_iter_searched': a.get('last_iter_searched'),
        'last_iter_nodes': a.get('last_iter_nodes'),
        'wasted_frac': a.get('wasted_frac'),
        'partial_searched_frac': (round(last['searched'] / a['n_legal'], 3)
                                  if stop == 'salvaged_partial' and a.get('n_legal') else None),
        'pv_score_drop': pv_drop, 'best_score_drop': best_drop,
        'best_changed_in_partial': (bool(prev and last['best'] != prev['best'])
                                    if stop == 'salvaged_partial' else None),
        'first_move_is_prev_pv': (bool(rs and prev and rs[0]['move'] == prev['best'])
                                  if stop == 'salvaged_partial' else None),
        'recheck_attempted': a.get('attempted'), 'recheck_aborted': a.get('aborted'),
        'root_source': a.get('source'),
    })
    return row

def _work(item):
    meta, g = item
    combo = _CTX['combo']
    rows = []
    for i in our_ply_indexes(g):
        fen, seen = combo.normalize({'moves': g['moves'], 'ply': i + 1})
        base = combo.replay(fen, seen)
        recorded = (g['log'][i] or {}).get('telemetry')
        rows.append({'key': meta['key'], 'ply': i + 1,
                     'root_telemetry': slim(base, recorded, g['moves'][i])})
    return meta['key'], rows

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--shard', default=None, help='i/n')
    ap.add_argument('--shard-list', default=None, help='逗号分隔片号,配合 --shard-total/--outdir,多池搬运时一任务打包多片')
    ap.add_argument('--shard-total', type=int, default=220)
    ap.add_argument('--outdir', default=None)
    ap.add_argument('--workers', type=int, default=2)
    ap.add_argument('--out', default='telemetry.jsonl')
    ap.add_argument('--elo', type=int, default=1800)
    ap.add_argument('--repo', default=os.path.join(HERE, '..'))
    ap.add_argument('--preflight', action='store_true')
    a = ap.parse_args()
    items = [it for it in load_games(['circleci', 'github', 'gitlab'])
             if it[0]['elo'] == a.elo]
    if a.preflight:
        # 云上对账门:抽 3 局各回放一手非书着,选着/节点/深度必须跟
        # 比赛记录全等。带网络增量浮点换机器可能漂,漂了整场不许开跑。
        _init(a.repo)
        picks = [items[0], items[len(items)//2], items[-1]]
        for meta, g in picks:
            idx = [i for i in our_ply_indexes(g)
                   if not (g['log'][i].get('telemetry') or {}).get('book')][3]
            combo = _CTX['combo']
            fen, seen = combo.normalize({'moves': g['moves'], 'ply': idx + 1})
            base = combo.replay(fen, seen)
            rec = g['log'][idx]['telemetry']
            ok = (base['move'] == g['moves'][idx]
                  and base['nodes'] == rec['nodes']
                  and base['completed_depth'] == rec['completed_depth'])
            print('PREFLIGHT', meta['key'], 'ply', idx + 1, base['move'],
                  base['nodes'], base['completed_depth'], 'OK' if ok else f"FAIL rec={rec}", flush=True)
            if not ok:
                sys.exit('PREFLIGHT FAIL: 云上回放跟比赛记录对不上,停')
        print('PREFLIGHT OK: 回放跟比赛记录全等')
        return
    shard_of = {}
    if a.shard_list:
        ids = [int(x) for x in a.shard_list.split(',')]
        for i in ids:
            for it in items[i::a.shard_total]: shard_of[it[0]['key']] = i
        items = [it for it in items if it[0]['key'] in shard_of]
        os.makedirs(a.outdir, exist_ok=True)
    elif a.shard:
        i, n = map(int, a.shard.split('/')); items = items[i::n]
    done = set()
    if not a.shard_list and os.path.exists(a.out):
        for l in open(a.out):
            try: done.add(json.loads(l)['key'])
            except Exception: pass
    todo = [it for it in items if it[0]['key'] not in done]
    print(f'遥测回放 {len(items)} 局(已完 {len(items)-len(todo)}),{a.workers} 进程', flush=True)
    t0 = time.time(); mism = 0; moves = 0
    fh = None if a.shard_list else open(a.out, 'a')
    with Pool(a.workers, initializer=_init, initargs=(a.repo,)) as p:
        for n, (key, rows) in enumerate(p.imap_unordered(_work, todo), 1):
            out_fh = (open(os.path.join(a.outdir, f"telemetry-{shard_of[key]}.jsonl"), 'a')
                      if a.shard_list else fh)
            for r in rows:
                out_fh.write(json.dumps(r, ensure_ascii=False) + '\n')
                moves += 1
                mism += not r['root_telemetry']['replay_matches_played']
            out_fh.flush()
            if a.shard_list: out_fh.close()
            print(f"{n}/{len(todo)} {key} moves={moves} mismatch={mism} "
                  f"elapsed={round(time.time()-t0)}s", flush=True)
    print(f'DONE games={len(todo)} moves={moves} replay_mismatch={mism} '
          f'elapsed={round(time.time()-t0)}s')

if __name__ == '__main__':
    main()
