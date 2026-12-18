#!/usr/bin/env python3
"""天梯全部输局/和棋/黑方开局的皮卡鱼深度16定位统计(只定位,不改代码)。

口径(写进 analysis-meta.json,以后复算照此):
- 输局:全部池子/档位/颜色的输局都评,不先挑哪一池。只评我方着法,
  每手评走子前(皮卡鱼正招+分)和实走后(对手视角翻回我方)。裁剪:
  崩盘定型后停——实走后我方分首次 <=-500cp(或被杀)之后再评 3 手我方着,
  后面的送子不再评(定位用不上,还最耗时间)。
- 转折点:优先取"均势或小劣时"(走子前我方 >=-200cp)的最大亏分手,
  避免把"已劣势再送一大口"误记成病根;同时留全场最大亏分、次大亏分
  (同口径次大+全场次大),每手明细全留,统一分类时不用重跑皮卡鱼。
- 杀棋分:mate 折成 +-(1500-10*|n|)cp 只为排序,原始 mate 单独记;
  cp 封顶 +-1500 再算亏分,免得极端大分把排序拽歪。实走=正招时亏分记 0
  (走子前后深度差一层,原始差值留 raw_loss_cp)。
- 咱分:按 score-scale-r41.md 分阶段换算(开局2.7/中盘3.1/残局2.3;
  阶段定法:大子RNCrnc<=5算残局,否则 ply<=20 开局,其余中盘)。
  换算只是换单位,不是咱引擎真看见了这么多。
- 和棋:评我方每手走子前分数轨迹+重复开始局面(最终三次重复的那个局面
  第一次出现时)。分类互斥:大起大落(曾>=+200且曾<=-200)/赢棋被拖和
  (曾>=+200)/劣势救和(曾<=-200)/真均势。红黑、档位、终局原因分开数。
  轨迹只在我方走子前采样,峰值可能漏掉对手刚送完、我方一手还回去的
  瞬间——读数时记得这条。
- 黑方前十手:全部黑局(胜和负都评,分类时有对照组),我方前10手逐手
  亏分;单手亏>=80cp(约220咱分)算错着。数成串(同局>=2手错着)、
  同类开局反复犯(按开局首着分箱+同局面同实走重复出错清单)。
- 2026-12-18 全评扩口径(教练+参谋):1400局全部评,红胜局也评。
  每局 moves_all = 我方每一手(红方强制首着除外)走子前+实走后,
  不裁剪——崩盘裁剪只留在转折点判读口径里(loss.moves 是裁剪前缀,
  与旧口径逐项一致),缓存本身不缺尾巴。威胁时钟判别力(胜局乱响)、
  漂移账、60-80稳定带、停表方式失误率都要胜/和对照,一次评齐省得
  后面几条线重跑皮卡鱼。实测全量去重123,611局面(旧裁剪口径约5.7万
  的2.2倍),深度16本机平均0.26秒/局面,云上分片完全扛得住。
- 强制步(沿用 coordination-full-r41.md 旧定义,好跟16.6%/5.4%对照):
  将军,或吃士象以上(A/B/N/C/R,吃兵不算)。每手对实走和正招分别记
  check/capture/forcing;被将(in_check_before)另记,不混进强制定义。
  将军判定拿全部139,698手棋谱的 in_check_before 对过,0不符。
- 和棋重复三档:三次重复的局看"重复开始"(最终重复局面第一次出现)
  时我方分,领先>=+100cp / 均势 / 落后<=-100cp,>=+200子集另记。
  只有领先被拖和是重复保护能捡回来的;60步无吃子/步数上限的和棋
  没有重复开始,单列并记终局分,不硬塞三档。
- 分叉点局面清单 positions-for-training.jsonl:转折点/次大/大亏分手
  (>=80cp)/重复开始/黑开局错着,带FEN+全强分+正招+来源局+标签,
  后面当网络训练集(先数据后尺寸)。eval-cache.json 本身也是全量标签。
- 遥测缺口(实查):棋谱 telemetry 只有 completed_depth/seconds/nodes/
  book 四项,运行器落盘时把 salvaged/root统计砍了。迭代完成情况靠
  replay_telemetry.py 原样回放1800档我方每一手补回(插桩影子记录,
  引擎本体不改),merge_shards.py 并进每手 root_telemetry。根层没有
  渴望窗(alpha每层从-INF起),经典意义的fail-low不存在;等价的"没
  解决就停表"用半截迭代采纳+上一层PV在新层大幅掉分来量,原始掉分
  全留,阈值下游定。天梯是固定节点6049792/手,不是固定时间——停表
  形状由局面复杂度决定,结论往时钟口径搬时记得这条。

工程:局面级缓存(eval-cache.json,开局大量重叠靠它省)、分批落盘+
--resume 断点续跑、多进程各带一个皮卡鱼、--shard i/n 可拆到 CI 跑。
用法:
  python3 analyze_root_recheck.py --smoke          # CircleCI 小样本验通
  python3 analyze_root_recheck.py                  # 三池全量(默认3进程)
  python3 analyze_root_recheck.py --workers 4 --pools circleci,github,gitlab
"""
import argparse, collections, json, os, subprocess, sys, time
from multiprocessing import Pool

ROOT = os.path.dirname(os.path.abspath(__file__))
GAMES = os.path.join(ROOT, 'games')
PF = os.environ.get('PIKAFISH_BIN') or os.path.expanduser('~/workspace/pikafish-training/Pikafish/src/pikafish')
START = "rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C5C1/9/RNBAKABNR w"
DEPTH = 16
COLLAPSE_CP, COLLAPSE_TAIL = -500, 3      # 崩盘线+之后再评几手我方着
TP_ELIGIBLE_CP = -200                     # 转折点候选:走子前 >= 此分
OPENING_ERROR_CP = 80
SCALE = {'opening': 2.7, 'middlegame': 3.1, 'endgame': 2.3}

# ---------- 棋盘(棋谱已由对局程序验过合法性,这里只摆子) ----------
def parse_fen(fen):
    p = fen.split(); b = [None] * 90
    for y, row in enumerate(p[0].split('/')):
        x = 0
        for ch in row:
            if ch.isdigit(): x += int(ch)
            else: b[y * 9 + x] = ch; x += 1
    return b, ('r' if len(p) < 2 or p[1] == 'w' else 'b')

def to_fen(b, t):
    rows = []
    for y in range(10):
        row = ''; e = 0
        for x in range(9):
            p = b[y * 9 + x]
            if p is None: e += 1
            else:
                if e: row += str(e); e = 0
                row += p
        if e: row += str(e)
        rows.append(row)
    return '/'.join(rows) + (' w' if t == 'r' else ' b')

def sq(s): return (9 - int(s[1])) * 9 + (ord(s[0]) - 97)

def positions(moves):
    """返回 len(moves)+1 个 FEN:第 i 个是第 i+1 手(ply i+1)走子前。"""
    b, turn = parse_fen(START); out = [to_fen(b, turn)]
    for m in moves:
        fr, to = sq(m[:2]), sq(m[2:4]); b[to] = b[fr]; b[fr] = None
        turn = 'b' if turn == 'r' else 'r'; out.append(to_fen(b, turn))
    return out

def phase_of(fen, ply):
    majors = sum(fen.split()[0].count(c) for c in 'RNCrnc')
    if majors <= 5: return 'endgame'
    return 'opening' if ply <= 20 else 'middlegame'

def in_check(b, turn):
    """turn 方将帅是否被将。车/炮(炮架)/马(别腿)/兵(过河横走)/照面。
    拿三池139,698手棋谱自带的 in_check_before 全量对过:0不符。"""
    ki = b.index('K' if turn == 'r' else 'k'); x, y = ki % 9, ki // 9
    enemy = str.islower if turn == 'r' else str.isupper
    for dx, dy in ((1,0),(-1,0),(0,1),(0,-1)):
        screens = 0; cx, cy = x+dx, y+dy
        while 0 <= cx < 9 and 0 <= cy < 10:
            p = b[cy*9+cx]
            if p:
                screens += 1
                if screens == 1 and enemy(p) and (p.upper() == 'R' or (p.upper() == 'K' and dx == 0)): return True
                if screens == 2:
                    if enemy(p) and p.upper() == 'C': return True
                    break
            cx += dx; cy += dy
    for dx, dy in ((1,2),(-1,2),(1,-2),(-1,-2),(2,1),(2,-1),(-2,1),(-2,-1)):
        nx, ny = x+dx, y+dy
        if not (0 <= nx < 9 and 0 <= ny < 10): continue
        p = b[ny*9+nx]
        if not p or not enemy(p) or p.upper() != 'N': continue
        leg = (nx, ny-(1 if dy > 0 else -1)) if abs(dy) == 2 else (nx-(1 if dx > 0 else -1), ny)
        if b[leg[1]*9+leg[0]] is None: return True
    if turn == 'r': cands, want = [(x,y-1,True),(x-1,y,y>=5),(x+1,y,y>=5)], 'p'
    else: cands, want = [(x,y+1,True),(x-1,y,y<=4),(x+1,y,y<=4)], 'P'
    return any(ok and 0 <= cx < 9 and 0 <= cy < 10 and b[cy*9+cx] == want
               for cx, cy, ok in cands)

def move_flags(fen, uci):
    """一手棋的强制性:将军/吃子/强制步(将军或吃士象以上,旧定义)。"""
    if not uci or len(uci) < 4 or uci == '(none)':
        return {'check': None, 'capture': None, 'forcing': None}
    b, turn = parse_fen(fen)
    fr, to = sq(uci[:2]), sq(uci[2:4]); cap = b[to]
    b[to] = b[fr]; b[fr] = None
    chk = in_check(b, 'b' if turn == 'r' else 'r')
    return {'check': chk, 'capture': cap,
            'forcing': bool(chk or (cap and cap.upper() in 'ABNCR'))}

# ---------- 皮卡鱼 ----------
class PFish:
    def __init__(self):
        self.p = subprocess.Popen([PF], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  text=True, bufsize=1, cwd=os.path.dirname(PF))
        self.send('uci'); self.wait('uciok')
        self.send('setoption name Threads value 1'); self.send('setoption name Hash value 128')
        self.send('isready'); self.wait('readyok')
    def send(self, s): self.p.stdin.write(s + '\n'); self.p.stdin.flush()
    def wait(self, t):
        while True:
            l = self.p.stdout.readline()
            if not l: raise RuntimeError('pikafish exited')
            if t in l: return l
    def eval(self, fen):
        self.send('ucinewgame'); self.send('setoption name Clear Hash')
        self.send('isready'); self.wait('readyok')
        self.send(f'position fen {fen}'); self.send(f'go depth {DEPTH}')
        cp = mate = None; best = None; pv = []; ld = 0
        while True:
            l = self.p.stdout.readline()
            if not l: raise RuntimeError('pikafish mid-search')
            if l.startswith('info') and ' score ' in l:
                a = l.split()
                try:
                    d = int(a[a.index('depth') + 1]); i = a.index('score')
                    k, v = a[i + 1], int(a[i + 2])
                except Exception: continue
                if d >= ld:
                    ld = d; cp, mate = (v, None) if k == 'cp' else (None, v)
                    pv = a[a.index('pv') + 1:][:8] if 'pv' in a else []
            if l.startswith('bestmove'):
                best = l.split()[1] if len(l.split()) > 1 else '(none)'; break
        return {'cp_stm': cp, 'mate_stm': mate, 'bestmove': best, 'pv': pv, 'depth': ld}

def capped_cp(ev):
    """走子方视角的封顶 cp(mate 折算只为排序)。"""
    if ev['mate_stm'] is not None:
        m = ev['mate_stm']
        return (1500 - 10 * abs(m)) * (1 if m > 0 else -1) if m else -1500
    return max(-1500, min(1500, ev['cp_stm'] or 0))

# ---------- 单局分析 ----------
class Evaluator:
    def __init__(self, cache):
        self.cache, self.new, self.hits, self.pf = cache, {}, 0, None
    def __call__(self, fen):
        if fen in self.cache: self.hits += 1; return self.cache[fen]
        if fen in self.new: self.hits += 1; return self.new[fen]
        if self.pf is None: self.pf = PFish()
        ev = self.pf.eval(fen); self.new[fen] = ev; return ev

def our_ply_indexes(g):
    """我方着法的 0 基下标。红方首着是开局轮换强制的,不是引擎选的——
    执红时跳过第 0 手(评了也算不到引擎头上),黑方全部是自己的。"""
    parity = 0 if g['our_color'] == 'red' else 1
    idx = [i for i in range(len(g['moves'])) if i % 2 == parity]
    return idx[1:] if g['our_color'] == 'red' else idx

def move_row(g, fens, i, evf, our_no):
    """评第 i 手(0基,我方着):走子前+实走后。"""
    fen, played = fens[i], g['moves'][i]
    before, after = evf(fen), evf(fens[i + 1])
    b_cp = capped_cp(before)              # 走子方=我方
    a_cp = -capped_cp(after)              # 走子后轮到对手,翻回我方
    raw = b_cp - a_cp
    ph = phase_of(fen, i + 1)
    log = g['log'][i] if i < len(g.get('log') or []) else {}
    return {
        'ply': i + 1, 'our_move_no': our_no, 'fen': fen, 'played': played,
        'bestmove': before['bestmove'], 'pv': before['pv'],
        'before_cp_our': b_cp, 'after_cp_our': a_cp,
        'mate_before_stm': before['mate_stm'], 'mate_after_stm': after['mate_stm'],
        'raw_loss_cp': raw,
        'loss_cp': 0 if played == before['bestmove'] else max(0, raw),
        # 杀棋不换算咱分(score-scale-r41规矩);|cp|>500换出来只有量级意义,标出来
        'mate_involved': before['mate_stm'] is not None or after['mate_stm'] is not None,
        'saturated': abs(b_cp) > 500 or abs(a_cp) > 500,
        'loss_our_points': None if (before['mate_stm'] is not None or after['mate_stm'] is not None)
                           else round((0 if played == before['bestmove'] else max(0, raw)) * SCALE[ph]),
        'phase': ph, 'piece': log.get('piece'), 'capture': log.get('capture'),
        'in_check_before': log.get('in_check_before'), 'tags': log.get('tags'),
        'telemetry': log.get('telemetry'),
        # 退役 v5.16r 手工评估(红方视角旧尺),不是网络分/搜索分(drift-r41.md)
        'handcrafted_eval_red_before': log.get('our_eval_red_before'),
        'material_red_before': log.get('material_red_before'),
        # 全评扩口径加的:局面后+对手正招/PV(威胁时钟要看对手能打什么),
        # 对手实走应着(漂移账:我方亏分+对手送分=轨迹变化),强制步标记,
        # 未封顶原始cp(封顶分在 before/after_cp_our,杀棋看 mate_*)。
        'fen_after': fens[i + 1],
        'after_bestmove': after['bestmove'], 'after_pv': after['pv'],
        'cp_before_raw_stm': before['cp_stm'], 'cp_after_raw_stm': after['cp_stm'],
        'opp_reply': g['moves'][i + 1] if i + 1 < len(g['moves']) else None,
        'played_flags': move_flags(fen, played),
        'best_flags': move_flags(fen, before['bestmove']),
        'played_is_best': played == before['bestmove'],
    }

def bucket(cp):
    return ('优势' if cp >= 200 else '均势' if cp >= -100 else
            '小劣' if cp >= TP_ELIGIBLE_CP else '已劣势')

def analyze_loss(g, fens, evf, rows_all):
    # 裁剪口径跟旧版逐项一致,只是从全量行里切前缀,不再少评局面
    rows, tail = [], None
    for r in rows_all:
        rows.append(r)
        if tail is None and r['after_cp_our'] <= COLLAPSE_CP:
            tail = COLLAPSE_TAIL
        elif tail is not None:
            tail -= 1
            if tail <= 0: break
    eligible = [r for r in rows if r['before_cp_our'] >= TP_ELIGIBLE_CP]
    by_loss = sorted(rows, key=lambda r: -r['loss_cp'])
    el_by_loss = sorted(eligible, key=lambda r: -r['loss_cp'])
    tp = el_by_loss[0] if el_by_loss else (by_loss[0] if by_loss else None)
    def slim(r):
        return None if r is None else dict(r, before_bucket=bucket(r['before_cp_our']))
    return {
        'evaluated_our_moves': len(rows),
        'cropped': len(rows) < len(rows_all),
        'our_moves_total': len(rows_all),
        'collapse_ply': next((r['ply'] for r in rows if r['after_cp_our'] <= COLLAPSE_CP), None),
        'turning_point': slim(tp),
        'turning_point_fallback': bool(tp and not el_by_loss),
        'second_eligible': slim(el_by_loss[1] if len(el_by_loss) > 1 else None),
        'max_loss_overall': slim(by_loss[0] if by_loss else None),
        'second_overall': slim(by_loss[1] if len(by_loss) > 1 else None),
        'losses_ge_80cp_before_collapse': sum(
            1 for r in rows if r['loss_cp'] >= 80 and r['before_cp_our'] >= TP_ELIGIBLE_CP),
        'moves': rows,
    }

def analyze_draw(g, fens, evf, rows_all):
    traj = [{'ply': r['ply'], 'our_move_no': r['our_move_no'], 'fen': r['fen'],
             'cp_our': r['before_cp_our'], 'mate_stm': r['mate_before_stm'],
             'bestmove': r['bestmove'], 'played': r['played']} for r in rows_all]
    # 重复开始:最终局面(三次重复的那个)第一次出现的位置
    rep = None
    if g['reason'] == '三次重复':
        final = fens[-1]; first = fens.index(final)
        ev = evf(final)
        stm_is_ours = (final.split()[1] == 'w') == (g['our_color'] == 'red')
        cp0 = capped_cp(ev) if stm_is_ours else -capped_cp(ev)
        rep = {'fen': final, 'first_seen_ply': first, 'final_ply': len(g['moves']),
               'occurrences': fens.count(final),
               'cp_our_at_repetition_start': cp0,
               'band': '领先' if cp0 >= 100 else '落后' if cp0 <= -100 else '均势',
               'bestmove_at_repetition_start': ev['bestmove'],
               'stm_is_ours': stm_is_ours, 'mate_stm': ev['mate_stm']}
    cps = [t['cp_our'] for t in traj] or [0]
    hi, lo = max(traj, key=lambda t: t['cp_our']), min(traj, key=lambda t: t['cp_our'])
    won, lost = max(cps) >= 200, min(cps) <= -200
    cls = ('大起大落' if won and lost else '赢棋被拖和' if won else
           '劣势救和' if lost else '真均势')
    return {
        'class': cls, 'ever_ge_200': won, 'ever_le_minus200': lost,
        'max_cp_our': hi['cp_our'], 'max_ply': hi['ply'],
        'min_cp_our': lo['cp_our'], 'min_ply': lo['ply'],
        'last_ge_200_ply': max((t['ply'] for t in traj if t['cp_our'] >= 200), default=None),
        'repetition': rep, 'trajectory': traj,
        'final_fen': fens[-1],
        'final_cp_our': (lambda ev: capped_cp(ev) if (fens[-1].split()[1] == 'w') == (g['our_color'] == 'red') else -capped_cp(ev))(evf(fens[-1])),
    }

def analyze_opening_black(g, fens, evf, rows_all):
    rows = rows_all[:10]
    errs = [r for r in rows if r['loss_cp'] >= OPENING_ERROR_CP]
    return {'moves': rows, 'error_count': len(errs),
            'error_plies': [r['ply'] for r in errs],
            'clustered_ge2': len(errs) >= 2,
            'total_loss_cp': sum(r['loss_cp'] for r in rows),
            'cp_our_after_10': rows[-1]['after_cp_our'] if rows else None}

def analyze_game(item, cache):
    meta, g = item
    evf = Evaluator(cache); fens = positions(g['moves'])
    out = dict(meta, reason=g['reason'], plies=g['plies'], opening=g.get('opening'),
               result=g.get('result'), seed=g.get('seed'))
    rows_all = [move_row(g, fens, i, evf, n)
                for n, i in enumerate(our_ply_indexes(g), 1)]
    out['moves_all'] = rows_all
    if meta['outcome'] == 'l': out['loss'] = analyze_loss(g, fens, evf, rows_all)
    if meta['outcome'] == 'd': out['draw'] = analyze_draw(g, fens, evf, rows_all)
    if g['our_color'] == 'black': out['opening_black'] = analyze_opening_black(g, fens, evf, rows_all)
    if evf.pf: evf.pf.send('quit')
    out['_cache_hits'] = evf.hits
    return out, evf.new

_CACHE = {}
def _init(cache): global _CACHE; _CACHE = cache
def _work(item): return analyze_game(item, _CACHE)

# ---------- 装载/汇总 ----------
def load_games(pools):
    items = []
    for pool in pools:
        d = os.path.join(GAMES, pool)
        if not os.path.isdir(d): continue
        for fn in sorted(os.listdir(d)):
            if not fn.endswith('.json'): continue
            g = json.load(open(os.path.join(d, fn)))
            outcome = 'd' if g['result'] == 'draw' else (
                'w' if g['result'] == g['our_color'] + '_win' else 'l')
            meta = {'key': f'{pool}/{fn}', 'pool': pool, 'file': fn,
                    'elo': (g.get('opponent') or {}).get('options', {}).get('UCI_Elo'),
                    'our_color': g['our_color'], 'game_index': g['game_index'],
                    'outcome': outcome, 'manifest_id': g.get('manifest_id')}
            items.append((meta, g))
    return items

def summarize(results):
    s = {}
    losses = [r for r in results if 'loss' in r]
    s['losses'] = {'n': len(losses), 'by_pool_elo_color': {}}
    grp = collections.defaultdict(list)
    for r in losses: grp[f"{r['pool']}/{r['elo']}/{r['our_color']}"].append(r)
    for k, v in sorted(grp.items()):
        tps = [r['loss']['turning_point'] for r in v if r['loss']['turning_point']]
        s['losses']['by_pool_elo_color'][k] = {
            'n': len(v),
            'tp_before_bucket': dict(collections.Counter(t['before_bucket'] for t in tps)),
            'tp_phase': dict(collections.Counter(t['phase'] for t in tps)),
            'tp_loss_cp_ge200': sum(t['loss_cp'] >= 200 for t in tps),
            'tp_loss_cp_lt120_gradual': sum(t['loss_cp'] < 120 for t in tps),
            'tp_ply_median': sorted(t['ply'] for t in tps)[len(tps)//2] if tps else None,
        }
    draws = [r for r in results if 'draw' in r]
    s['draws'] = {'n': len(draws), 'by_pool_elo_color_reason': {}}
    grp = collections.defaultdict(list)
    for r in draws: grp[f"{r['pool']}/{r['elo']}/{r['our_color']}/{r['reason']}"].append(r)
    for k, v in sorted(grp.items()):
        s['draws']['by_pool_elo_color_reason'][k] = dict(
            n=len(v), **collections.Counter(r['draw']['class'] for r in v))
    blacks = [r for r in results if 'opening_black' in r]
    s['opening_black'] = {'n_games': len(blacks), 'by_pool_elo_outcome': {}, 'by_opening': {}}
    grp = collections.defaultdict(list)
    for r in blacks: grp[f"{r['pool']}/{r['elo']}/{r['outcome']}"].append(r)
    for k, v in sorted(grp.items()):
        s['opening_black']['by_pool_elo_outcome'][k] = {
            'n': len(v), 'games_with_error': sum(r['opening_black']['error_count'] > 0 for r in v),
            'games_clustered_ge2': sum(r['opening_black']['clustered_ge2'] for r in v),
            'total_errors': sum(r['opening_black']['error_count'] for r in v),
            'mean_total_loss_cp': round(sum(r['opening_black']['total_loss_cp'] for r in v) / len(v), 1)}
    grp = collections.defaultdict(list)
    for r in blacks: grp[r['opening']].append(r)
    for k, v in sorted(grp.items()):
        s['opening_black']['by_opening'][k] = {
            'n': len(v), 'games_with_error': sum(r['opening_black']['error_count'] > 0 for r in v),
            'games_clustered_ge2': sum(r['opening_black']['clustered_ge2'] for r in v),
            'mean_total_loss_cp': round(sum(r['opening_black']['total_loss_cp'] for r in v) / len(v), 1)}
    # 同局面同实走重复出错(同类开局反复犯的最硬证据)
    seen = collections.defaultdict(list)
    for r in blacks:
        for m in r['opening_black']['moves']:
            if m['loss_cp'] >= OPENING_ERROR_CP:
                seen[(m['fen'], m['played'])].append((r['key'], m))
    s['opening_black']['recurring_error_positions'] = [
        {'fen': fen, 'played': played, 'count': len(v),
         'bestmove': v[0][1]['bestmove'], 'loss_cp': v[0][1]['loss_cp'],
         'ply': v[0][1]['ply'], 'games': [k for k, _ in v]}
        for (fen, played), v in sorted(seen.items(), key=lambda x: -len(x[1])) if len(v) >= 2]
    return s

def _pct(a, b): return round(100 * a / b, 1) if b else None

def summarize_extra(results):
    s = {}
    # 覆盖 + 每手亏分分布(胜/和/负对照,漂移账和稳定带的原始读数)
    s['coverage'] = {}
    grp = collections.defaultdict(list)
    for r in results: grp[f"{r['elo']}/{r['our_color']}/{r['outcome']}"].append(r)
    for k, v in sorted(grp.items()):
        rows = [m for r in v for m in r['moves_all']]
        quiet = [m for m in rows if not m['mate_involved']]
        s['coverage'][k] = {
            'games': len(v), 'our_moves': len(rows),
            'mean_loss_cp_all': round(sum(m['loss_cp'] for m in rows) / len(rows), 1) if rows else None,
            'mean_loss_cp_no_mate': round(sum(m['loss_cp'] for m in quiet) / len(quiet), 1) if quiet else None,
            'pct_loss_ge80': _pct(sum(m['loss_cp'] >= 80 for m in rows), len(rows)),
            'pct_loss_ge200': _pct(sum(m['loss_cp'] >= 200 for m in rows), len(rows)),
            'pct_played_best': _pct(sum(m['played_is_best'] for m in rows), len(rows))}
    # 和棋:重复开始三档(1800关键数,2000另列);非重复和棋单列终局分
    s['draws_repetition'] = {}
    for elo in sorted({r['elo'] for r in results}):
        ds = [r for r in results if r['elo'] == elo and 'draw' in r]
        rep = [r for r in ds if r['draw']['repetition']]
        other = [r for r in ds if not r['draw']['repetition']]
        def bands(v):
            cps = [r['draw']['repetition']['cp_our_at_repetition_start'] for r in v]
            return {'n': len(v),
                    '领先_ge100': sum(c >= 100 for c in cps),
                    '其中_ge200': sum(c >= 200 for c in cps),
                    '均势': sum(-100 < c < 100 for c in cps),
                    '落后_le-100': sum(c <= -100 for c in cps),
                    '其中_le-200': sum(c <= -200 for c in cps),
                    'median_cp': sorted(cps)[len(cps)//2] if cps else None}
        s['draws_repetition'][str(elo)] = {
            'draws_total': len(ds),
            'by_reason': dict(collections.Counter(r['reason'] for r in ds)),
            'repetition_all': bands(rep),
            'repetition_red': bands([r for r in rep if r['our_color'] == 'red']),
            'repetition_black': bands([r for r in rep if r['our_color'] == 'black']),
            'non_repetition': {'n': len(other),
                               'final_cp_ge100': sum(r['draw']['final_cp_our'] >= 100 for r in other),
                               'final_cp_le-100': sum(r['draw']['final_cp_our'] <= -100 for r in other)},
            'trajectory_class': dict(collections.Counter(r['draw']['class'] for r in ds))}
    # 强制步复核:转折点 / 大亏分手 / 全部手,三个分母都给(旧16.6/5.4是
    # 非根层大失分子样本,分母不同不能直接比,报告里写清)
    def forcing(rows):
        rows = [m for m in rows if m and m['best_flags']['forcing'] is not None]
        bf = sum(m['best_flags']['forcing'] for m in rows)
        pf = sum(m['played_flags']['forcing'] for m in rows)
        return {'n': len(rows), 'best_forcing_pct': _pct(bf, len(rows)),
                'played_forcing_pct': _pct(pf, len(rows)),
                'best_only': sum(m['best_flags']['forcing'] and not m['played_flags']['forcing'] for m in rows),
                'played_only': sum(m['played_flags']['forcing'] and not m['best_flags']['forcing'] for m in rows),
                'both': sum(m['best_flags']['forcing'] and m['played_flags']['forcing'] for m in rows),
                'in_check_before_pct': _pct(sum(bool(m['in_check_before']) for m in rows), len(rows)),
                'best_check_pct': _pct(sum(bool(m['best_flags']['check']) for m in rows), len(rows)),
                'played_check_pct': _pct(sum(bool(m['played_flags']['check']) for m in rows), len(rows))}
    s['forcing'] = {}
    for elo in sorted({r['elo'] for r in results}):
        v = [r for r in results if r['elo'] == elo]
        tps = [r['loss']['turning_point'] for r in v if 'loss' in r]
        allrows = [m for r in v for m in r['moves_all']]
        s['forcing'][str(elo)] = {
            'turning_points': forcing(tps),
            'turning_points_red': forcing([r['loss']['turning_point'] for r in v if 'loss' in r and r['our_color'] == 'red']),
            'turning_points_black': forcing([r['loss']['turning_point'] for r in v if 'loss' in r and r['our_color'] == 'black']),
            'big_loss_ge80_before_ge-200': forcing([m for m in allrows if m['loss_cp'] >= 80 and m['before_cp_our'] >= TP_ELIGIBLE_CP]),
            'all_our_moves': forcing(allrows),
            'all_our_moves_not_in_check': forcing([m for m in allrows if not m['in_check_before']])}
    return s

def training_positions(results):
    """分叉点局面清单:一行一局面(同局同手合并标签),FEN+全强分+正招+来源。
    先数据后尺寸——训练线自己按标签筛,这里不替它扔东西。"""
    out = {}
    def add(r, m, tag, fen=None, cp=None, best=None, mate=None):
        key = (r['key'], m['ply'] if m else None, fen or (m or {}).get('fen'))
        if key not in out:
            out[key] = {'fen': fen or m['fen'], 'source_game': r['key'],
                        'pool': r['pool'], 'elo': r['elo'], 'our_color': r['our_color'],
                        'outcome': r['outcome'], 'opening': r['opening'],
                        'ply': m['ply'] if m else None,
                        'cp_our': cp if cp is not None else m['before_cp_our'],
                        'mate_stm': mate if m is None else m['mate_before_stm'],
                        'bestmove': best or (m or {}).get('bestmove'),
                        'pv': (m or {}).get('pv'), 'played': (m or {}).get('played'),
                        'loss_cp': (m or {}).get('loss_cp'),
                        'phase': (m or {}).get('phase'), 'tags': []}
        if tag not in out[key]['tags']: out[key]['tags'].append(tag)
    for r in results:
        by_ply = {m['ply']: m for m in r['moves_all']}
        if 'loss' in r:
            for tag in ('turning_point', 'second_eligible', 'max_loss_overall'):
                t = r['loss'][tag]
                if t: add(r, by_ply[t['ply']], tag)
        if 'draw' in r and r['draw']['repetition']:
            rep = r['draw']['repetition']
            # 重复开始局面未必轮到我方,单独一行,ply记首次出现位置
            add(r, None, 'repetition_start', fen=rep['fen'],
                cp=rep['cp_our_at_repetition_start'],
                best=rep['bestmove_at_repetition_start'], mate=rep['mate_stm'])
            out[(r['key'], None, rep['fen'])]['ply'] = rep['first_seen_ply']
        for m in r['moves_all']:
            if m['loss_cp'] >= 80 and m['before_cp_our'] >= TP_ELIGIBLE_CP:
                add(r, m, 'big_loss_ge80')
        if 'opening_black' in r:
            for m in r['opening_black']['moves']:
                if m['loss_cp'] >= OPENING_ERROR_CP: add(r, m, 'opening_black_error')
    return sorted(out.values(), key=lambda x: (x['source_game'], x['ply'] or 0))

def write_results(results, cache, outdir, meta):
    os.makedirs(outdir, exist_ok=True)
    results = sorted(results, key=lambda r: r['key'])
    def dump(name, obj, indent=1):
        with open(os.path.join(outdir, name), 'w') as f:
            json.dump(obj, f, ensure_ascii=False, indent=indent)
    dump('all-games.json', results, indent=None)
    dump('turning-points.json', [r for r in results if 'loss' in r], indent=None)
    dump('draws.json', [r for r in results if 'draw' in r], indent=None)
    dump('opening-black.json', [r for r in results if 'opening_black' in r], indent=None)
    with open(os.path.join(outdir, 'eval-cache.json'), 'w') as f:
        json.dump(cache, f, ensure_ascii=False)
    pos = training_positions(results)
    with open(os.path.join(outdir, 'positions-for-training.jsonl'), 'w') as f:
        for row in pos: f.write(json.dumps(row, ensure_ascii=False) + '\n')
    summary = summarize(results); summary.update(summarize_extra(results))
    summary['training_positions'] = {'n': len(pos),
        'by_tag': dict(collections.Counter(t for row in pos for t in row['tags']))}
    if meta.get('_stop_type'): summary['stop_type'] = meta.pop('_stop_type')
    dump('summary.json', summary)
    dump('analysis-meta.json', meta)
    return summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pools', default='circleci,github,gitlab')
    ap.add_argument('--workers', type=int, default=3)
    ap.add_argument('--smoke', action='store_true', help='CircleCI分层小样本,只验通')
    ap.add_argument('--resume', action='store_true')
    ap.add_argument('--shard', default=None, help='i/n,拆到CI跑时用')
    ap.add_argument('--batch', type=int, default=24)
    a = ap.parse_args()
    t0 = time.time()
    pools = ['circleci'] if a.smoke else a.pools.split(',')
    outdir = os.path.join(ROOT, 'smoke' if a.smoke else 'results')
    if a.shard: outdir += f"-shard{a.shard.replace('/', 'of')}"
    os.makedirs(outdir, exist_ok=True)
    items = load_games(pools)
    # 全评:1400局一局不落(红胜局是对照组,见文件头扩口径)
    if a.smoke:
        def pick(pred, n): return [it for it in items if pred(it[0], it[1])][:n]
        sel = (pick(lambda m, g: m['outcome'] == 'l' and m['our_color'] == 'black', 4)
               + pick(lambda m, g: m['outcome'] == 'l' and m['our_color'] == 'red', 2)
               + pick(lambda m, g: m['outcome'] == 'd' and g['reason'] == '三次重复' and m['our_color'] == 'black', 2)
               + pick(lambda m, g: m['outcome'] == 'd' and g['reason'] == '三次重复' and m['our_color'] == 'red', 2)
               + pick(lambda m, g: m['outcome'] == 'd' and g['reason'] != '三次重复', 1)
               + pick(lambda m, g: m['outcome'] == 'w' and m['our_color'] == 'black', 2)
               + pick(lambda m, g: m['outcome'] == 'w' and m['our_color'] == 'red', 2))
        seen = set(); items = [it for it in sel if not (it[0]['key'] in seen or seen.add(it[0]['key']))]
    if a.shard:
        i, n = map(int, a.shard.split('/')); items = items[i::n]
    cache_path = os.path.join(outdir, 'eval-cache.json')
    ckpt_path = os.path.join(outdir, 'checkpoint.json')
    cache = json.load(open(cache_path)) if a.resume and os.path.exists(cache_path) else {}
    results = json.load(open(ckpt_path)) if a.resume and os.path.exists(ckpt_path) else []
    done = {r['key'] for r in results}
    todo = [it for it in items if it[0]['key'] not in done]
    print(f'要评 {len(items)} 局(已完成 {len(done)},缓存 {len(cache)} 局面),{a.workers} 进程', flush=True)
    new_positions = 0
    for s in range(0, len(todo), a.batch):
        batch = todo[s:s + a.batch]
        with Pool(a.workers, initializer=_init, initargs=(cache,)) as p:
            for out, new in p.imap_unordered(_work, batch):
                results.append(out)
                for fen, ev in new.items():
                    if fen not in cache: cache[fen] = ev; new_positions += 1
        json.dump(cache, open(cache_path, 'w'))
        json.dump(results, open(ckpt_path, 'w'), ensure_ascii=False)
        print(f"  {len(results)}/{len(items)} 局,缓存 {len(cache)} 局面,"
              f"已用 {round(time.time()-t0)}s", flush=True)
    elapsed = time.time() - t0
    meta = {'depth': DEPTH, 'pikafish': PF, 'pools': pools, 'smoke': a.smoke,
            'shard': a.shard,
            'games_analyzed': len(results), 'workers': a.workers,
            'new_positions_evaluated': new_positions, 'cache_positions_total': len(cache),
            'cache_hits': sum(r.get('_cache_hits', 0) for r in results),
            'elapsed_seconds': round(elapsed, 1),
            'seconds_per_new_position_wall': round(elapsed / new_positions, 3) if new_positions else None,
            'positions_per_game': round(new_positions / len(todo), 1) if todo else None,
            'cropping': '缓存不裁剪:全部局我方每手走子前+实走后(红强制首着除外);'
                        f'转折点判读仍按旧口径裁剪(崩盘<={COLLAPSE_CP}cp后{COLLAPSE_TAIL}手),loss.moves是裁剪前缀。',
            'tp_rule': f'走子前>={TP_ELIGIBLE_CP}cp 的最大亏分手优先,全场最大/次大另记',
            'forcing_def': '将军或吃士象以上(A/B/N/C/R),沿用 coordination-full-r41.md',
            'repetition_bands': '重复开始我方分:领先>=+100cp/均势/落后<=-100cp,>=200子集另记',
            'opening_error_cp': OPENING_ERROR_CP, 'scale': SCALE,
            'finished_at': time.strftime('%FT%TZ', time.gmtime())}
    summary = write_results(results, cache, outdir, meta)
    print(json.dumps(meta, ensure_ascii=False, indent=1))
    print(json.dumps({k: summary[k] for k in ('coverage','draws_repetition','forcing','training_positions')},
                     ensure_ascii=False, indent=1)[:6000])

if __name__ == '__main__':
    main()
