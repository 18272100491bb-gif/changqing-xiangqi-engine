#!/usr/bin/env python3
"""GitLab 双档天梯聚合：1800/2000 各 300 局，分档分色报胜和负、
得分率+Wilson CI、换算 Elo+CI；同池两档刻度差；主机记录汇总。
两池读数不合并——与 Actions 1800 场的对照在报告层做，这里只交本池账。
逐局验身（manifest/指纹/kwargs/对手 sha/限强/种子），不合标 INVALID。
"""
import glob, json, math, os, sys

SRC = sys.argv[1] if len(sys.argv) > 1 else '.'

def wilson(p, n, z=1.96):
    if n == 0: return (0.0, 1.0)
    d = 1 + z*z/n; c = (p + z*z/(2*n))/d
    h = z*math.sqrt(p*(1-p)/n + z*z/(4*n*n))/d
    return (max(0.0, c-h), min(1.0, c+h))

def ediff(p):
    p = min(max(p, 1e-9), 1-1e-9); return 400*math.log10(p/(1-p))

def block(games, elo):
    w = sum(g['result'] == ('red_win' if g['our_color']=='red' else 'black_win') for g in games)
    d = sum(g['result']=='draw' for g in games); n = len(games); l = n-w-d
    p = (w+d/2)/n if n else 0; lo, hi = wilson(p, n)
    return {'n':n,'w':w,'d':d,'l':l,'score_rate':round(p,4),
            'wilson95':[round(lo,4),round(hi,4)],
            'equivalent_rating':round(elo+ediff(p),1),
            'equivalent_rating_ci95':[round(elo+ediff(lo),1),round(elo+ediff(hi),1)]}

out = {'pool':'gitlab saas-linux-small-amd64 2vCPU','tiers':{},'invalid':[]}
total_valid = 0
for elo in (1800, 2000):
    man = json.load(open(f'match_manifest_ladder_gitlab_{elo}_r41.json'))
    arm = man['arms']['COMBO']; sb = int(man['seed_base']); prefix = man['file_prefix']
    games, seen = [], set()
    for fn in sorted(glob.glob(os.path.join(SRC,'**',f'{prefix}-COMBO-*-game-*.json'), recursive=True)):
        g = json.load(open(fn)); key = (g['our_color'], g['game_index'])
        want_seed = sb+g['game_index'] if g['our_color']=='red' else sb+400000+g['game_index']
        ok = (g.get('manifest_id')==man['match_id']
              and g.get('arm_report',{}).get('fingerprint_nodes')==arm['fingerprint']['nodes']
              and g.get('arm_report',{}).get('kwargs')==arm['kwargs']
              and g.get('opponent',{}).get('binary_sha256')==man['opponent']['binary_sha256']
              and g.get('opponent',{}).get('options',{}).get('UCI_Elo')==elo
              and g.get('seed')==want_seed)
        if not ok or key in seen:
            out['invalid'].append({'elo':elo,'file':os.path.basename(fn)}); continue
        seen.add(key); games.append(g)
    t = {'valid':len(games),'expected':300,'total':block(games,elo) if games else None}
    for c in ('red','black'):
        gs=[g for g in games if g['our_color']==c]
        if gs: t[c]=block(gs,elo)
    reasons={}
    for g in games: reasons[g.get('reason')]=reasons.get(g.get('reason'),0)+1
    t['reasons']=reasons
    if games: t['avg_plies']=round(sum(g['plies'] for g in games)/len(games),1)
    out['tiers'][str(elo)]=t; total_valid+=len(games)
    if games:
        b=t['total']; print(f"GitLab {elo}: {b['n']}局 {b['w']}胜{b['d']}和{b['l']}负 "
              f"得分率{b['score_rate']:.1%} CI{b['wilson95']} Elo≈{b['equivalent_rating']} CI{b['equivalent_rating_ci95']}")

a,b = out['tiers']['1800']['total'], out['tiers']['2000']['total']
if a and b:
    out['same_pool_scale_check'] = {
      'rating_from_1800': a['equivalent_rating'], 'rating_from_2000': b['equivalent_rating'],
      'gap': round(b['equivalent_rating']-a['equivalent_rating'],1),
      'note':'同池同主机，两档反推坐标之差即官方刻度在本段的偏差方向；与Actions 1800场之差才含主机偏移，两笔账分开读'}
hosts=[]
for fn in sorted(glob.glob(os.path.join(SRC,'**','host.json'), recursive=True)):
    try: hosts.append(json.load(open(fn)))
    except Exception: pass
out['hosts']={'n':len(hosts),
  'cpu_models':sorted({h.get('cpu_model','') for h in hosts}),
  'pikafish_1s_nodes':sorted(h.get('pikafish_1s_unlimited_startpos',{}).get('nodes',0) for h in hosts)}
for elo in ('1800','2000'):
    t=out['tiers'][elo]
    if 'red' in t and 'black' in t:
        t['red_minus_black_score_points']=round((t['red']['score_rate']-t['black']['score_rate'])*100,2)
out['reading_rule']='教练口径:先对照红黑差异与两池主机差异(GitLab1800 vs Actions1800,含host bench),差异不大再算合并估值;差异大就分开报,不无脑合并。'
out['valid']=total_valid; out['expected']=600
json.dump(out, open('ladder-gitlab-summary.json','w'), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False, indent=1))
if total_valid!=600 or out['invalid']:
    print(f"AGG INCOMPLETE valid={total_valid}/600 invalid={len(out['invalid'])}"); sys.exit(1)
