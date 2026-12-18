#!/usr/bin/env python3
"""组合版根层回放：给局面+历史，原样复现一手棋并把根层摊开看。

复现口径照抄天梯运行器 run_ladder_r41.py 的 play_one，一个字没
发挥：组合版 kwargs（rootfix 开、rootreserve 关、小网络增量、
use_book 开、depth=99、time_limit=None），显式 max_nodes=6049792，
seen = 截至当前（含当前）全部局面的 FEN 集合。首着是运行器强制
的开局着，不是引擎选的，批量取局面时别把 ply1 喂进来（喂了会
按引擎口径回放，对不上是必然的）。

根层候选表引擎本体不暴露，走上一轮审计那条路：make_instr.py 从
csearch.c 生成只加影子记录的拷贝，编译成独立 .so，cengine 的
_lib 换过去。引擎本体一字不改，影子代码不参与判断，等价性由
validate.py 实测（插桩 vs 原版 vs 比赛记录三方对账）。

单局面:
  python3 replay_root.py --fen '... w' --seen seen.json
  python3 replay_root.py --game ../ladder-local/games/glloc-COMBO-black-game-0.json --ply 40
批量（JSONL 进出，断点续跑，可分片可多进程）:
  python3 replay_root.py --batch positions.jsonl --out out.jsonl \
      --probes deep --jobs 2 --shard 0 --shards 50

批量输入每行一个局面，字段三选一给局面+历史：
  {fen, seen:[fen,...]}                      # seen 含当前局面
  {fen, history_fens:[...]}                  # 同上，别名
  {moves:[uci,...], ply:40}                  # 从开局走，ply 是 1 起的手数
  {start_fen, history_moves:[uci,...]}       # 任意起点+着法史
外加 id（续跑靠它）、played、pika_best（有就顺带判别）、
pika_scores {move:cp}（可选），其余字段原样带进输出的 input 里。
"""
import argparse
import ctypes
import hashlib
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
BUDGET = 6049792
# 天梯三池清单里 COMBO 臂的 kwargs，逐项照抄（--manifest 时以清单为准并验哈希）
COMBO_KWARGS = dict(depth=99, time_limit=None, tt_mode='flat',
                    mate_scan=True, use_book=True, node_budget=BUDGET,
                    tmfix=True, qsfix=True, lazyeval=False, rootfix=True,
                    rootreserve=False, nnue=True,
                    nnue_weights='small-net1.bin', nnue_incremental=True)
# 本地在 round41/root-recheck/，仓库在隔壁；上云时工具被拷进
# 仓库的 root_recheck/，仓库就是上一级。两种摆法都认。
DEFAULT_REPO = next(
    (d for d in (os.path.join(HERE, '..', 'ladder-local', 'repo'),
                 os.path.join(HERE, '..'), HERE)
     if os.path.exists(os.path.join(d, 'csearch.c'))),
    os.path.join(HERE, '..', 'ladder-local', 'repo'))


def build_instr(repo, force=False):
    """生成+编译插桩拷贝。源文件哈希记在旁边，源变了就重编。"""
    instr = os.path.join(HERE, 'instr')
    os.makedirs(instr, exist_ok=True)
    so = os.path.join(instr, '_csearch_instr.so')
    stamp = os.path.join(instr, 'source-sha256.txt')
    h = hashlib.sha256()
    for name in ('csearch.c', 'cboard.c', 'eval_c.c', 'nnue.c',
                 'eval_tables.h', 'zobrist_tables.h'):
        h.update(open(os.path.join(repo, name), 'rb').read())
    digest = h.hexdigest()
    if (not force and os.path.exists(so) and os.path.exists(stamp)
            and open(stamp).read().strip() == digest):
        return so
    subprocess.run([sys.executable, os.path.join(HERE, 'make_instr.py'),
                    repo, os.path.join(instr, 'csearch_instr.c')],
                   check=True)
    subprocess.run(['gcc', '-O3', '-shared', '-fPIC', '-o', so,
                    os.path.join(instr, 'csearch_instr.c'),
                    os.path.join(repo, 'eval_c.c'), '-I', repo],
                   check=True)
    open(stamp, 'w').write(digest + '\n')
    return so


def _signatures(lib):
    """cengine._load 里那套签名，抄给插桩 .so，再补诊断入口。"""
    lib.cs_root.restype = ctypes.c_int
    lib.cs_root.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int,
                            ctypes.c_double, ctypes.c_int,
                            ctypes.c_longlong] + \
                           [ctypes.POINTER(ctypes.c_int)] + \
                           [ctypes.POINTER(ctypes.c_int)] + \
                           [ctypes.POINTER(ctypes.c_longlong)] + \
                           [ctypes.POINTER(ctypes.c_int)] + \
                           [ctypes.POINTER(ctypes.c_long)] + \
                           [ctypes.POINTER(ctypes.c_int)] * 7
    for n in ('cs_reset', 'cs_seen_clear'):
        getattr(lib, n).restype = None
    lib.cs_seen_add.restype = None
    lib.cs_seen_add.argtypes = [ctypes.c_char_p]
    lib.cs_set_flags.restype = None
    lib.cs_set_flags.argtypes = [ctypes.c_int] * 3
    lib.cs_set_root_flags.restype = None
    lib.cs_set_root_flags.argtypes = [ctypes.c_int] * 2
    lib.cs_last_root_stats.restype = None
    lib.cs_last_root_stats.argtypes = [ctypes.POINTER(ctypes.c_int),
                                       ctypes.c_int]
    lib.cs_last_salvaged.restype = ctypes.c_int
    lib.cs_last_main_frac.restype = ctypes.c_double
    lib.cs_iter_times.restype = ctypes.c_int
    lib.cs_iter_times.argtypes = [ctypes.POINTER(ctypes.c_double),
                                  ctypes.c_int]
    lib.cs_counters.restype = None
    lib.cs_counters.argtypes = [ctypes.POINTER(ctypes.c_longlong)] * 4
    lib.cs_set_nnue.restype = None
    lib.cs_set_nnue.argtypes = [ctypes.c_int]
    lib.cs_get_nnue.restype = ctypes.c_int
    lib.cs_nnue_load.restype = ctypes.c_int
    lib.cs_nnue_load.argtypes = [ctypes.c_char_p]
    lib.cs_nnue_eval_f.restype = ctypes.c_double
    lib.cs_nnue_eval_f.argtypes = [ctypes.c_char_p, ctypes.c_int]
    lib.cs_nnue_eval.restype = ctypes.c_int
    lib.cs_nnue_eval.argtypes = [ctypes.c_char_p, ctypes.c_int]
    lib.cs_set_nnue_inc.restype = None
    lib.cs_set_nnue_inc.argtypes = [ctypes.c_int]
    lib.cs_get_nnue_inc.restype = ctypes.c_int
    lib.cs_nnue_inc_counters.restype = None
    lib.cs_nnue_inc_counters.argtypes = \
        [ctypes.POINTER(ctypes.c_longlong)] * 3
    lib.cs_audit_json.restype = ctypes.c_char_p
    lib.cs_audit_json.argtypes = []
    lib.cs_diag_move_value.restype = ctypes.c_int
    lib.cs_diag_move_value.argtypes = [
        ctypes.c_char_p, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        ctypes.c_longlong, ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_longlong), ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_int)]
    lib.cs_diag_threat.restype = ctypes.c_int
    lib.cs_diag_threat.argtypes = [ctypes.c_char_p, ctypes.c_int,
                                   ctypes.c_int]
    lib.cs_diag_tt_pv.restype = ctypes.c_int
    lib.cs_diag_tt_pv.argtypes = [ctypes.c_char_p, ctypes.c_int,
                                  ctypes.c_int, ctypes.POINTER(ctypes.c_int),
                                  ctypes.POINTER(ctypes.c_int),
                                  ctypes.POINTER(ctypes.c_int), ctypes.c_int]
    return lib


class Combo:
    """一个进程一份：仓库的 cengine + 插桩 .so + 组合版配置。"""

    def __init__(self, repo=DEFAULT_REPO, manifest=None, stock=False):
        self.repo = os.path.abspath(repo)
        self.stock = stock
        self.kwargs = dict(COMBO_KWARGS)
        self.budget = BUDGET
        if manifest:
            m = json.load(open(manifest))
            spec = m['arms']['COMBO']
            for rel, want in spec.get('extra_files_sha256', {}).items():
                got = hashlib.sha256(
                    open(os.path.join(self.repo, rel), 'rb').read()
                ).hexdigest()
                assert got == want, f'{rel} sha256 {got} != 清单 {want}'
            self.kwargs = dict(spec['kwargs'])
            self.budget = int(spec.get('max_nodes', BUDGET))
        if self.repo not in sys.path:
            sys.path.insert(0, self.repo)
        import cengine
        self.ev = cengine
        if not stock:
            # 原版 .so 干脆不加载，cengine._lib 直接指插桩版，
            # 免得两个 .so 的同名符号在进程里打架
            cengine._lib = _signatures(
                ctypes.CDLL(build_instr(self.repo)))
        self.eng = cengine.Engine(**self.kwargs)

    # ---- 局面+历史的三种给法，统一成 (fen, seen列表) ----
    def normalize(self, spec):
        ev = self.ev
        if spec.get('moves') is not None:
            ply = int(spec['ply'])          # 1 起：回放第 ply 手
            hist = list(spec['moves'])[:ply - 1]
            return self._walk(ev.START_FEN, hist)
        if spec.get('history_moves') is not None:
            return self._walk(spec.get('start_fen') or ev.START_FEN,
                              list(spec['history_moves']))
        fen = spec['fen']
        seen = spec.get('seen') or spec.get('history_fens') or [fen]
        if fen not in seen:
            seen = list(seen) + [fen]       # 运行器口径：seen 含当前
        return fen, list(seen)

    def _walk(self, start_fen, hist):
        """照运行器：每到一个局面先记 seen，再走子。"""
        ev = self.ev
        board, turn = ev.parse_fen(start_fen)
        seen = []
        for uci in hist + [None]:
            fen = ev.to_fen(board, turn)
            if fen not in seen:
                seen.append(fen)
            if uci is None:
                return fen, seen
            frm, to = ev.uci_to_move(uci)
            assert board[frm] is not None, f'历史着法 {uci} 起点没子'
            board[to], board[frm] = board[frm], None
            turn = 'b' if turn == 'r' else 'r'

    def replay(self, fen, seen, budget=None):
        ev, eng = self.ev, self.eng
        budget = self.budget if budget is None else budget
        board, turn = ev.parse_fen(fen)
        t0 = time.time()
        mv, score = eng.best_move(board[:], turn, seen=set(seen),
                                  max_nodes=int(budget))
        wall = time.time() - t0
        st = dict(eng.last_stats)
        out = {'fen': fen, 'turn': turn, 'budget': int(budget),
               'move': ev.move_to_uci(mv) if mv else None, 'score': score,
               'book': bool(st.get('book')),
               'nodes': st.get('nodes'),
               'completed_depth': st.get('completed_depth'),
               'salvaged': st.get('salvaged'), 'wall': round(wall, 2),
               'stats': {k: v for k, v in st.items()
                         if isinstance(v, (int, float, bool, str))
                         or v is None}}
        out['pv'] = st.get('root_pv')
        if self.stock or out['book'] or not mv:
            out['audit'] = None
            out['tt_pv'] = None
            return out
        out['audit'] = self._audit()
        out['pv'] = out['audit']['pv']
        # TT 线必须紧跟搜索取，探针会清表
        out['tt_pv'] = self._tt_pv(board, turn, out['pv'])
        return out

    def _audit(self):
        ev = self.ev
        a = json.loads(self.eng._lib.cs_audit_json().decode())

        def U(m):
            return (ev.move_to_uci((m // 90, m % 90))
                    if m is not None and m >= 0 else None)

        def rows(rr):
            return [{'move': U(r[0]), 'alpha_before': r[1],
                     'pre_penalty': r[2], 'penalty': r[3], 'score': r[4],
                     'exact': bool(r[5]),
                     'bound': not bool(r[5])} for r in rr]

        a['pv'] = U(a['pv'])
        a['pick'] = U(a['pick'])
        a['rs'] = rows(a['rs'])
        a['complete'] = rows(a['complete'])
        a['ord_adopted'] = [U(m) for m in a['ord_adopted']]
        a['iters'] = [{'depth': r[0], 'searched': r[1], 'best': U(r[2]),
                       'best_score': r[3], 'aborted': bool(r[4]),
                       'nodes_end': r[5]} for r in a['iters']]
        a['cands'] = [{'move': U(c[0]), 'init': c[1], 'threat': c[2],
                       'pool': bool(c[3]), 'group': bool(c[4]),
                       'band': bool(c[5]), 'eligible': bool(c[6]),
                       'tied': bool(c[7]), 'final': c[8],
                       'exact_init': bool(c[9]), 'exact_final': bool(c[10]),
                       'has_exact': bool(c[11]), 'exact_value': c[12]}
                      for c in a['cands']]
        a['rs_n'] = len(a['rs'])
        a['missing_from_rs'] = [m for m in a['ord_adopted']
                                if m not in {r['move'] for r in a['rs']}]
        # 节点花在哪了：最后一层中止的迭代烧了多少、其中搜完几手。
        # 半截采纳时那笔钱买到了几手的深一层分，sn=0 时纯属白烧
        # （实测见过一手烧掉 27% 预算一手没搜完），这是根层预算
        # 管理的直接读数，分类时不单独定罪，汇总时要看分布。
        it = a['iters']
        if it:
            last = it[-1]
            prev_end = it[-2]['nodes_end'] if len(it) > 1 else 0
            a['last_iter_nodes'] = last['nodes_end'] - prev_end
            a['last_iter_searched'] = last['searched']
            a['last_iter_aborted'] = last['aborted']
            a['wasted_frac'] = (round(a['last_iter_nodes'] /
                                      max(1, last['nodes_end']), 4)
                                if last['aborted'] and last['searched'] == 0
                                else 0.0)
        return a

    def _tt_pv(self, board, turn, first_uci):
        if not first_uci:
            return None
        ev = self.ev
        frm, to = ev.uci_to_move(first_uci)
        moves = (ctypes.c_int * 32)()
        depths = (ctypes.c_int * 32)()
        flags = (ctypes.c_int * 32)()
        k = self.eng._lib.cs_diag_tt_pv(
            ev._encode(board), 0 if turn == 'r' else 1, frm * 90 + to,
            moves, depths, flags, 32)
        return [{'move': ev.move_to_uci((moves[i] // 90, moves[i] % 90)),
                 'tt_depth': depths[i], 'tt_flag': flags[i]}
                for i in range(k)]

    def probe(self, fen, seen, uci, depth, cap=40000000):
        """冷启动全窗定深搜一手。撞安全帽显式报 aborted。"""
        ev, lib = self.ev, self.eng._lib
        board, turn = ev.parse_fen(fen)
        frm, to = ev.uci_to_move(uci)
        assert (frm, to) in ev.legal_moves(board, turn), \
            f'探针着法 {uci} 在这个局面不合法'
        lib.cs_seen_clear()
        for s in seen:
            lib.cs_seen_add(s.encode())
        # 探针要跟回放同配置：best_move 每步都会重声明开关，这里
        # 也重声明一遍，免得靠上一次调用的残留
        kw = self.kwargs
        lib.cs_set_flags(1 if kw['tmfix'] else 0, 1 if kw['qsfix'] else 0,
                         1 if kw['lazyeval'] else 0)
        lib.cs_set_nnue(1 if kw.get('nnue') else 0)
        lib.cs_set_nnue_inc(1 if kw.get('nnue_incremental') else 0)
        lib.cs_set_root_flags(1 if kw['rootfix'] else 0,
                              1 if kw['rootreserve'] else 0)
        val, nodes = ctypes.c_int(0), ctypes.c_longlong(0)
        pre, pen = ctypes.c_int(0), ctypes.c_int(0)
        t0 = time.time()
        ab = lib.cs_diag_move_value(
            ev._encode(board), 0 if turn == 'r' else 1, frm * 90 + to,
            int(depth), int(cap), ctypes.byref(val), ctypes.byref(nodes),
            ctypes.byref(pre), ctypes.byref(pen))
        return {'move': uci, 'depth': int(depth), 'cap': int(cap),
                'aborted': bool(ab),
                'value': None if ab else val.value,
                'pre_penalty': None if ab else pre.value,
                'penalty': None if ab else pen.value,
                'nodes': nodes.value, 'wall': round(time.time() - t0, 2)}

    def threat(self, fen, uci):
        ev = self.ev
        board, turn = ev.parse_fen(fen)
        frm, to = ev.uci_to_move(uci)
        return self.eng._lib.cs_diag_threat(
            ev._encode(board), 0 if turn == 'r' else 1, frm * 90 + to)

    def analyze(self, spec, probes='deep', deep_plus=2,
                extra_mults=(), same_cap=40000000, deep_cap=160000000):
        """一局面的全套：回放 +（有正招时）探针 + 判别。"""
        from classify import classify
        fen, seen = self.normalize(spec)
        base = self.replay(fen, seen)
        base['played'] = spec.get('played')
        base['seen_n'] = len(seen)
        res = {'id': spec.get('id'), 'input': {k: v for k, v in spec.items()
                                               if k not in ('seen',
                                                            'history_fens')},
               'base': base, 'probes': {}, 'extra_budgets': {}}
        pika = spec.get('pika_best')
        played = spec.get('played') or base['move']
        # 书着没完成深度，探针无从定深；回放对不上实走也不浪费算力
        can_probe = (pika and not base['book']
                     and base['completed_depth']
                     and base['move'] == played and pika != played)
        if probes != 'none' and can_probe:
            d0 = int(base['completed_depth'])
            moves = []
            for m in (played, pika, base.get('pv')):
                if m and m not in moves:
                    moves.append(m)
            res['probes']['same'] = {
                m: self.probe(fen, seen, m, d0, same_cap) for m in moves}
            # 深探针占全套八成节点，同深度已经能定罪的局面别烧：
            # 'deep' 只给「真偏爱实走」和灰区加深（评估/深度靠它分），
            # 'deep-all' 全烧，留给想看翻盘分布的时候
            sp, sk = (res['probes']['same'].get(played),
                      res['probes']['same'].get(pika))
            need_deep = probes == 'deep-all' or (
                sp and sk and sp['value'] is not None
                and sk['value'] is not None
                and sp['value'] - sk['value'] > -13)
            if probes in ('deep', 'deep-all') and need_deep:
                res['probes']['deep'] = {
                    m: self.probe(fen, seen, m, d0 + deep_plus, deep_cap)
                    for m in moves}
            res['threats'] = {m: self.threat(fen, m) for m in moves}
        for mult in extra_mults:
            r = self.replay(fen, seen, budget=int(self.budget * mult))
            res['extra_budgets'][str(mult)] = r
        if pika:
            res['verdict'] = classify(
                base, res['probes'], pika_best=pika, played=played,
                extra_budgets=res['extra_budgets'] or None,
                pika_scores=spec.get('pika_scores'))
        return res


# ---- 批量 ----
_CTX = {}


def _init_worker(repo, manifest, opts):
    _CTX['combo'] = Combo(repo, manifest)
    _CTX['opts'] = opts


def _work(spec):
    o = _CTX['opts']
    try:
        return _CTX['combo'].analyze(
            spec, probes=o['probes'], deep_plus=o['deep_plus'],
            extra_mults=o['extra_mults'], same_cap=o['same_cap'],
            deep_cap=o['deep_cap'])
    except Exception as e:                     # 一局面坏了不拖死整片
        return {'id': spec.get('id'), 'error': f'{type(e).__name__}: {e}'}


def run_batch(args):
    rows = [json.loads(l) for l in open(args.batch) if l.strip()]
    rows = [r for i, r in enumerate(rows)
            if i % args.shards == args.shard]
    done = set()
    if os.path.exists(args.out):
        for l in open(args.out):
            try:
                r = json.loads(l)
                if not r.get('error'):
                    done.add(r.get('id'))
            except Exception:
                pass
    todo = [r for r in rows if r.get('id') not in done]
    print(f'片 {args.shard}/{args.shards}: 共 {len(rows)}，已完 '
          f'{len(rows) - len(todo)}，待跑 {len(todo)}', flush=True)
    opts = {'probes': args.probes, 'deep_plus': args.deep_plus,
            'extra_mults': [float(x) for x in args.extra_mults.split(',')
                            if x],
            'same_cap': args.same_cap, 'deep_cap': args.deep_cap}
    t0 = time.time()
    with open(args.out, 'a') as fh:
        if args.jobs > 1 and todo:
            from multiprocessing import Pool
            with Pool(args.jobs, initializer=_init_worker,
                      initargs=(args.repo, args.manifest, opts)) as p:
                it = p.imap_unordered(_work, todo)
                for n, r in enumerate(it, 1):
                    fh.write(json.dumps(r, ensure_ascii=False) + '\n')
                    fh.flush()
                    print(f"{n}/{len(todo)} {r.get('id')} "
                          f"{(r.get('verdict') or {}).get('primary', r.get('error', 'ok'))} "
                          f"elapsed={round(time.time() - t0)}s", flush=True)
        else:
            _init_worker(args.repo, args.manifest, opts)
            for n, spec in enumerate(todo, 1):
                r = _work(spec)
                fh.write(json.dumps(r, ensure_ascii=False) + '\n')
                fh.flush()
                print(f"{n}/{len(todo)} {r.get('id')} "
                      f"{(r.get('verdict') or {}).get('primary', r.get('error', 'ok'))} "
                      f"elapsed={round(time.time() - t0)}s", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--repo', default=DEFAULT_REPO)
    ap.add_argument('--manifest', default=None)
    ap.add_argument('--fen')
    ap.add_argument('--seen', help='JSON 文件：FEN 列表')
    ap.add_argument('--game', help='天梯棋谱 JSON')
    ap.add_argument('--ply', type=int)
    ap.add_argument('--pika-best')
    ap.add_argument('--batch')
    ap.add_argument('--out')
    ap.add_argument('--probes', choices=('none', 'same', 'deep', 'deep-all'),
                    default='deep')
    ap.add_argument('--deep-plus', type=int, default=2)
    ap.add_argument('--extra-mults', default='',
                    help='逗号分隔，如 2,4：整手加节点重放')
    ap.add_argument('--same-cap', type=int, default=40000000)
    ap.add_argument('--deep-cap', type=int, default=160000000)
    ap.add_argument('--jobs', type=int, default=1)
    ap.add_argument('--shard', type=int, default=0)
    ap.add_argument('--shards', type=int, default=1)
    args = ap.parse_args()
    if args.batch:
        assert args.out, '批量要给 --out'
        run_batch(args)
        return
    combo = Combo(args.repo, args.manifest)
    if args.game:
        g = json.load(open(args.game))
        spec = {'moves': g['moves'], 'ply': args.ply,
                'played': g['moves'][args.ply - 1],
                'id': f"{os.path.basename(args.game)}:ply{args.ply}"}
    else:
        spec = {'fen': args.fen,
                'seen': json.load(open(args.seen)) if args.seen else None}
    if args.pika_best:
        spec['pika_best'] = args.pika_best
    res = combo.analyze(
        spec, probes=args.probes, deep_plus=args.deep_plus,
        extra_mults=[float(x) for x in args.extra_mults.split(',') if x],
        same_cap=args.same_cap, deep_cap=args.deep_cap)
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
