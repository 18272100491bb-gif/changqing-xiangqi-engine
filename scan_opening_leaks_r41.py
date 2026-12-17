#!/usr/bin/env python3
"""R41 开局大亏扫描：教练原则「补丁只补大亏的棋」。

只出清单，不改引擎。引擎 = 新默认（opening/r41-patch 分支 cengine，
opening_patch=False，节点预算 6,049,792，use_book=True；开赛前定深
指纹对 [85393, 37806, 108504]）。

树怎么长（写死，报告里原样引用）：
- 引擎着法确定性一手（带路径 seen，跟实战运行器同口径），分支只来自
  对方着法。引擎执黑扫 ply 2/4/6/8 的决策，执红扫 ply 1/3/5/7。
- 对方第一手：皮卡鱼 d16 MultiPV16 里亏分 <=50cp 的着法，∪ 主流
  开局强制清单（中炮/仙人指路/飞相/起马/进仕/中兵/边兵等，见
  FORCED_RED_FIRST / FORCED_BLACK_REPLY），按皮卡鱼分排序，执黑线
  上限 16 手、执红线（黑应招）上限 14 手。强制着若不在 MultiPV
  里，单独 searchmoves d16 补分，rank 记 null。
- 对方后续着法：d16 MultiPV8，取亏分 <=阈值的前 cap 手；够格的
  不足 3 手时补足前 3 手。执黑线对方第 2/3/4 手 cap=6/4/3、
  阈值 40/40/30cp；执红线对方第 2/3 手 cap=7/5、阈值 40/40cp
  （执红首着是库招确定性一手，树先天窄，后续 cap 给宽一点平衡）。
- 同层 FEN 去重（保留对方累计亏分最小的那条路径，另记转置路径数）；
  seen 按保留路径走，转置路径的 seen 差异不单独扫，报告里注明。

亏分口径与 opening-probe-r41 逐字一致：走前 d16 单 PV 最优分（引擎
视角）减 实走后 d16 对方最优分取负。皮卡鱼 Threads1 Hash256，每
局面 ucinewgame+Clear Hash。
大亏线 >=50cp，观察区 30-50cp，30 以下只进原始 JSON 不进报告清单。
"""
import json, os, subprocess, sys, time
from multiprocessing import Pool

REPO = os.environ.get('SCAN_REPO', '/root/scan-repo')
PF = os.environ.get('PIKAFISH', '/root/Pikafish/src/pikafish')
OUT = os.environ.get('SCAN_OUT', '/root/opening-scan')
sys.path.insert(0, REPO)
START = "rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C5C1/9/RNBAKABNR w"
FP_WANT = [85393, 37806, 108504]
FP_POS = [START,
          'r1bakab1r/9/1cn4c1/p1p1p1p1p/9/9/P1P1P1P1P/1C2C4/9/RNBAKABNR w',
          'rnbakabnr/9/1c5c1/p1p1p1p1p/9/2P3P2/P3P3P/1C5C1/9/RNBAKABNR w']
# 主流开局强制清单（UCI）。红首着：中炮 h2e2/b2e2、仙人指路 c3c4/g3g4、
# 飞相 c0e2/g0e2、起马 b0c2/h0g2、进仕 d0e1/f0e1、中兵 e3e4、边兵 a3a4/i3i4。
FORCED_RED_FIRST = ['h2e2', 'b2e2', 'c3c4', 'g3g4', 'c0e2', 'g0e2',
                    'b0c2', 'h0g2', 'd0e1', 'f0e1', 'e3e4', 'a3a4', 'i3i4']
# 引擎执红（库招中炮）时黑的主流应招：屏风马/反宫马方向的马、顺炮/列炮
# 中炮对挺、左炮封车方向炮平、飞象、进卒。只收合法的，脚本会验。
FORCED_BLACK_REPLY = ['b9c7', 'h9g7', 'b7e7', 'h7e7', 'b7c7', 'h7g7',
                      'c9e7', 'g9e7', 'c6c5', 'g6g5', 'e6e5']
# (对方第几手): (cap, 阈值cp)；第 1 手走特殊规则
EXPAND = {
    'b': {2: (6, 40), 3: (4, 40), 4: (3, 30)},   # 引擎执黑，对方=红
    'r': {2: (7, 40), 3: (5, 40)},               # 引擎执红，对方=黑
}
FIRST_CAP = {'b': 16, 'r': 14}


class PFish:
    def __init__(self):
        self.p = subprocess.Popen([PF], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True,
                                  bufsize=1, cwd=os.path.dirname(PF))
        self.send('uci'); self.wait('uciok')
        self.send('setoption name Threads value 1')
        self.send('setoption name Hash value 256')
        self.send('isready'); self.wait('readyok')

    def send(self, s):
        self.p.stdin.write(s + '\n'); self.p.stdin.flush()

    def wait(self, t):
        while True:
            l = self.p.stdout.readline()
            if not l:
                raise RuntimeError('pf exited')
            if t in l:
                return l

    def go(self, fen, depth=16, mpv=1, searchmoves=None):
        self.send('ucinewgame'); self.send('setoption name Clear Hash')
        self.send(f'setoption name MultiPV value {mpv}')
        self.send('isready'); self.wait('readyok')
        self.send(f'position fen {fen}')
        cmd = f'go depth {depth}'
        if searchmoves:
            cmd += ' searchmoves ' + ' '.join(searchmoves)
        self.send(cmd)
        lines, best, seen_d = {}, None, -1
        while True:
            l = self.p.stdout.readline()
            if not l:
                raise RuntimeError('pf mid')
            if l.startswith('info') and ' score ' in l and ' pv ' in l:
                a = l.split()
                try:
                    d = int(a[a.index('depth') + 1])
                    if d > depth:
                        continue
                    if d > seen_d:
                        seen_d, lines = d, {}
                    elif d < seen_d:
                        continue
                    k = int(a[a.index('multipv') + 1]) if 'multipv' in a else 1
                    i = a.index('score'); kind, v = a[i + 1], int(a[i + 2])
                    pv = a[a.index('pv') + 1:]
                except Exception:
                    continue
                cp = v if kind == 'cp' else (10000 - abs(v)) * (1 if v > 0 else -1)
                lines[k] = {'move': pv[0], 'cp': cp,
                            'mate': v if kind == 'mate' else None,
                            'pv': pv[:8]}
            if l.startswith('bestmove'):
                best = l.split()[1]
                break
        return best, [lines[k] for k in sorted(lines)]


import cengine  # noqa: E402

_W = {}


def worker_init():
    _W['pf'] = PFish()
    _W['e'] = cengine.Engine(depth=99, time_limit=None, use_book=True,
                              node_budget=6049792, tmfix=True, qsfix=True,
                              lazyeval=False, opening_patch=False)


def apply_uci(fen, uci):
    board, turn = cengine.parse_fen(fen)
    m = cengine.uci_to_move(uci)
    board[m[1]] = board[m[0]]; board[m[0]] = None
    return cengine.to_fen(board, 'b' if turn == 'r' else 'r')


def legal_uci(fen):
    board, turn = cengine.parse_fen(fen)
    return {cengine.move_to_uci(m) for m in cengine.legal_moves(board, turn)}


def expand_opponent(pf, fen, engine_color, opp_num):
    """对方在 fen 行棋，返回 [(着法, meta)]。"""
    legal = legal_uci(fen)
    if opp_num == 1:
        _, lines = pf.go(fen, 16, mpv=16)
        best_cp = lines[0]['cp']
        cand = {}
        for i, L in enumerate(lines):
            if best_cp - L['cp'] <= 50:
                cand[L['move']] = {'rank': i + 1, 'cp_loss': best_cp - L['cp'],
                                   'forced': False}
        forced = FORCED_RED_FIRST if engine_color == 'b' else FORCED_BLACK_REPLY
        for mv in forced:
            if mv not in legal or mv in cand:
                if mv in cand:
                    cand[mv]['forced'] = True
                continue
            _, ll = pf.go(fen, 16, searchmoves=[mv])
            cp = ll[0]['cp'] if ll else None
            cand[mv] = {'rank': None,
                        'cp_loss': (best_cp - cp) if cp is not None else None,
                        'forced': True}
        items = sorted(cand.items(),
                       key=lambda kv: (kv[1]['cp_loss'] is None,
                                       kv[1]['cp_loss'] or 0))
        return items[:FIRST_CAP[engine_color]]
    cap, thr = EXPAND[engine_color][opp_num]
    _, lines = pf.go(fen, 16, mpv=8)
    best_cp = lines[0]['cp']
    ok = [(L['move'], {'rank': i + 1, 'cp_loss': best_cp - L['cp'],
                       'forced': False})
          for i, L in enumerate(lines) if best_cp - L['cp'] <= thr]
    if len(ok) < 3:
        ok = [(L['move'], {'rank': i + 1, 'cp_loss': best_cp - L['cp'],
                           'forced': False}) for i, L in enumerate(lines[:3])]
    return ok[:cap]


def do_node(task):
    """一个引擎决策局面：实选着 + d16 亏分 + （非叶）对方展开。"""
    pf, e = _W['pf'], _W['e']
    fen, color = task['fen'], task['engine_color']
    board, turn = cengine.parse_fen(fen)
    assert turn == color
    t0 = time.time()
    m, score = e.best_move(list(board), color, seen=set(task['seen']))
    played = cengine.move_to_uci(m)
    stats = dict(e.last_stats)
    best, lines = pf.go(fen, 16)
    before_cp = lines[0]['cp']
    fen_after = apply_uci(fen, played)
    _, alines = pf.go(fen_after, 16)
    after_cp_opp = alines[0]['cp'] if alines else None
    rec = dict(task)
    rec.update({'played': played, 'engine_score': score,
                'book': bool(stats.get('book')),
                'engine_nodes': stats.get('nodes'),
                'engine_depth': stats.get('completed_depth'),
                'pf_best': best, 'pf_before_cp': before_cp,
                'pf_pv': lines[0]['pv'],
                'fen_after': fen_after,
                'pf_after_cp_opp': after_cp_opp,
                'loss_cp': before_cp - (-after_cp_opp) if after_cp_opp is not None else -10000,
                'seconds': round(time.time() - t0, 2)})
    children = []
    nxt = task['next_opp_num']
    if nxt and alines:
        seen2 = task['seen'] + [fen, fen_after]
        for mv, meta in expand_opponent(pf, fen_after, color, nxt):
            children.append({
                'fen': apply_uci(fen_after, mv), 'engine_color': color,
                'ply': task['ply'] + 2,
                'path': task['path'] + [played, mv],
                'opp_meta': task['opp_meta'] + [dict(move=mv, **meta)],
                'seen': seen2, 'next_opp_num': task['next_next']})
    return rec, children


def fingerprint():
    nodes = []
    for fen in FP_POS:
        board, turn = cengine.parse_fen(fen)
        e = cengine.Engine(depth=5, time_limit=None, tt_mode='flat',
                           mate_scan=False, use_book=False)
        e.best_move(board, turn)
        nodes.append(e.last_stats['nodes'])
    return nodes


NEXT_NEXT = {'b': {2: 3, 3: 4, 4: None}, 'r': {1: 2, 2: 3, 3: None}}
SHARD = int(os.environ.get('SHARD_INDEX', '0'))
TOTAL = int(os.environ.get('SHARD_TOTAL', '1'))
POOL_N = int(os.environ.get('SCAN_POOL', '4'))


def main():
    os.makedirs(OUT, exist_ok=True)
    fp = fingerprint()
    print('fingerprint', fp, 'want', FP_WANT, 'shard', SHARD, '/', TOTAL, flush=True)
    if fp != FP_WANT:
        raise SystemExit(f'指纹不符 {fp} != {FP_WANT}，停')
    worker_init()
    pf = _W['pf']
    # 初始子树（每片确定性重算同一清单，再按估计权重贪心分片；
    # 跨片同层转置在回收聚合时按原规则全局去重+剪枝，见聚合脚本）
    black0 = []
    for mv, meta in expand_opponent(pf, START, 'b', 1):
        black0.append({'fen': apply_uci(START, mv), 'engine_color': 'b',
                       'ply': 2, 'path': [mv],
                       'opp_meta': [dict(move=mv, **meta)],
                       'seen': [START], 'next_opp_num': 2})
    red_root = {'fen': START, 'engine_color': 'r', 'ply': 1, 'path': [],
                'opp_meta': [], 'seen': [], 'next_opp_num': 1, 'next_next': 2}
    red_rec, red_kids = do_node(red_root)
    units = [(100, n) for n in black0] + [(43, n) for n in red_kids]
    loads = [0] * TOTAL
    mine = []
    for w, n in units:
        s = loads.index(min(loads))
        loads[s] += w
        if s == SHARD:
            mine.append(n)
    print('units', len(units), 'black', len(black0), 'red_kids', len(red_kids),
          'loads', loads, 'mine', [(n['engine_color'], n['path']) for n in mine], flush=True)
    all_recs = [red_rec] if SHARD == 0 else []
    nodes = mine
    with Pool(POOL_N, initializer=worker_init) as pool:
        while nodes:
            for n in nodes:
                n['next_next'] = NEXT_NEXT[n['engine_color']].get(n['next_opp_num'])
            t0 = time.time()
            results = pool.map(do_node, nodes)
            recs = [r for r, _ in results]
            kids = [c for _, cs in results for c in cs]
            # 片内同(色,ply,FEN)去重：保留对方累计亏分最小
            kids.sort(key=lambda c: sum(m['cp_loss'] or 0 for m in c['opp_meta']))
            seen_fen, dedup = {}, []
            for c in kids:
                k = (c['engine_color'], c['ply'], c['fen'])
                if k in seen_fen:
                    seen_fen[k]['transpositions'] = seen_fen[k].get('transpositions', 0) + 1
                    continue
                seen_fen[k] = c; dedup.append(c)
            print(f"shard={SHARD} nodes={len(nodes)} plys={sorted({(n['engine_color'],n['ply']) for n in nodes})} "
                  f"big={sum(r['loss_cp']>=50 for r in recs)} watch={sum(30<=r['loss_cp']<50 for r in recs)} "
                  f"kids={len(kids)} dedup={len(dedup)} {round(time.time()-t0)}s", flush=True)
            all_recs += recs
            json.dump(all_recs, open(f'{OUT}/scan-raw-shard{SHARD}.json', 'w'), ensure_ascii=False)
            nodes = dedup
    meta = {'shard': SHARD, 'total': TOTAL, 'fingerprint': fp,
            'units': [(n['engine_color'], n['path']) for n in mine],
            'black_roots': len(black0), 'red_kids': len(red_kids),
            'records': len(all_recs)}
    json.dump(meta, open(f'{OUT}/scan-meta-shard{SHARD}.json', 'w'), ensure_ascii=False, indent=1)
    print('TOTAL shard', SHARD, len(all_recs), flush=True)


if __name__ == '__main__':
    main()
