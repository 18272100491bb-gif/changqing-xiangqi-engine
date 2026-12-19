#!/usr/bin/env python3
"""r44 红库验证共用件：引擎 kwargs（逐项写死）、限强对手、查库、裁定循环。

裁定口径逐字沿用 run_qcheck_screen.py / run_calib_ucielo_r41.py：
240 半步上限、无合法着按绝杀/困毙判负、三次重复和、60 步无吃子和、
非法着判负。历史着（到起点局面为止）走同一个循环回放，重复计数和
无吃子计数跟正常对局一模一样，不开小灶。
"""
import hashlib, json, os, subprocess, sys, time

LINES = ['g3g4', 'c3c4', 'h2e2', 'b2e2']  # 兵三/兵七/炮二平五/炮八平五（match_runner.OPENINGS 注释口径）
LINE_NAME = {'g3g4': '兵三进一', 'c3c4': '兵七进一', 'h2e2': '炮二平五', 'b2e2': '炮八平五'}
GAME_NODES = 2016597          # 筛选口径 = 天梯 6,049,792 的三分之一（qcheck 同款）
OPP_ELO, OPP_MOVETIME_MS = 1800, 1000
OPP_BIN_SHA256 = '2d2c73c740b01b8e6d525492712c09015629442a84d6d6392d58beadda22b188'
OPP_NNUE_SHA256 = '9bed5ed4f2f356d361c859728c68b1f9103fa982e5d9fe658b38f71dcbcec0a9'
FINGERPRINT = {'depth': 5, 'nodes': [73599, 34211, 62724], 'positions': [
    'rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C5C1/9/RNBAKABNR w',
    'r1bakab1r/9/1cn4c1/p1p1p1p1p/9/9/P1P1P1P1P/1C2C4/9/RNBAKABNR w',
    'rnbakabnr/9/1c5c1/p1p1p1p1p/9/2P3P2/P3P3P/1C5C1/9/RNBAKABNR w']}

def engine_kwargs(nodes=GAME_NODES):
    """master 8be9e58 当前默认逐项写死，参考 r43_book.py init_worker 并补 bank_ext_fix。

    与默认只有三处实验性差别，都明说：node_budget 缩到筛选口径；
    use_book=False 两臂都关（旧硬编码红书不许混进任何一臂，新库由
    harness 自己查字典，这样不依赖建库线的 red_book 钩子合没合）；
    black_book=False（咱只执红，开着也碰不到，关掉省一次加载、账也干净）。
    """
    return dict(depth=99, time_limit=None, tt_mode='flat', mate_scan=True,
        use_book=False, node_budget=int(nodes), tmfix=True, qsfix=True, lazyeval=False,
        rootfix=True, rootreserve=False, nnue=True, nnue_weights='small-net2.bin',
        nnue_incremental=True, nnue_v2=True, node_bank=True, rep_split=False,
        bank_ext_fix=True, black_book=False, black_book_path=None)

def load_book(path):
    d = json.load(open(path))
    moves = dict(d['moves'] if isinstance(d, dict) and 'moves' in d else d)
    if not moves: raise RuntimeError(f'库是空的: {path}')
    bad = [f for f in moves if not f.endswith(' w')]
    if bad: raise RuntimeError(f'红库里有 {len(bad)} 条不是红方行棋（例 {bad[0]}），先查建库产物再跑')
    return moves, (d.get('meta', {}) if isinstance(d, dict) else {})

def sha256_of(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for c in iter(lambda: f.read(1 << 20), b''): h.update(c)
    return h.hexdigest()

def setup_repo(repo):
    sys.path.insert(0, os.path.abspath(repo))
    import engine_v516r as E, cengine
    return E, cengine

def attest_engine(cengine, nodes=GAME_NODES, check_fingerprint=True):
    kw = engine_kwargs(nodes)
    eng = cengine.Engine(**kw)
    readback = {k: getattr(eng, k, '<missing>') for k in kw}
    if readback != kw:
        raise RuntimeError(f'ATTEST FAIL kwargs 回读 {readback} != {kw}')
    out = {'kwargs': kw}
    if check_fingerprint:
        got = []
        for fen in FINGERPRINT['positions']:
            board, turn = cengine.parse_fen(fen)
            k = dict(kw); k.update(depth=FINGERPRINT['depth'], time_limit=None,
                                   mate_scan=False, use_book=False)
            e = cengine.Engine(**k); e.best_move(board, turn)
            got.append(e.last_stats['nodes'])
        if got != FINGERPRINT['nodes']:
            raise RuntimeError(f'ATTEST FAIL 指纹 {got} != master 8be9e58 的 {FINGERPRINT["nodes"]}，'
                               '引擎不是说好的那版，拒跑')
        out['fingerprint_nodes'] = got
    return out

def attest_opponent(bin_path):
    got = sha256_of(bin_path)
    nnue = os.path.join(os.path.dirname(os.path.abspath(bin_path)), 'pikafish.nnue')
    got_n = sha256_of(nnue) if os.path.exists(nnue) else None
    if got != OPP_BIN_SHA256 or got_n != OPP_NNUE_SHA256:
        raise RuntimeError(f'OPP ATTEST FAIL binary={got} nnue={got_n}，不是 Pikafish-2023-03-05 发布版，拒跑')
    return {'release': 'Pikafish-2023-03-05', 'binary_sha256': got, 'nnue_sha256': got_n,
            'UCI_Elo': OPP_ELO, 'movetime_ms': OPP_MOVETIME_MS, 'Threads': 1, 'Hash': 128}

class Opp:
    """限强皮卡鱼。每局一个新进程：置换表/内部随机状态不许跨局跨臂漏。

    这个版本没有种子选项（uci 选项实查：Skill Level/UCI_Elo 有，seed 没有），
    所以随机性控不了同种子，靠同局面配对 + 两臂顺序随机 + 足够局数，见 README。
    """
    def __init__(self, path, elo=OPP_ELO):
        self.p = subprocess.Popen([os.path.abspath(path)], stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, text=True, bufsize=1,
            cwd=os.path.dirname(os.path.abspath(path)))
        self.send('uci'); self.wait('uciok')
        for k, v in {'Threads': 1, 'Hash': 128, 'UCI_LimitStrength': 'true', 'UCI_Elo': elo}.items():
            self.send(f'setoption name {k} value {v}')
        self.send('isready'); self.wait('readyok')
        self.send('ucinewgame'); self.send('isready'); self.wait('readyok')
    def send(self, s): self.p.stdin.write(s + '\n'); self.p.stdin.flush()
    def wait(self, t):
        while True:
            l = self.p.stdout.readline()
            if not l: raise RuntimeError('pikafish 死了')
            if t in l: return l
    def move(self, moves, movetime=OPP_MOVETIME_MS):
        self.send('position startpos' + (' moves ' + ' '.join(moves) if moves else ''))
        self.send(f'go movetime {movetime}')
        return self.wait('bestmove').split()[1]
    def close(self):
        try: self.send('quit'); self.p.wait(timeout=5)
        except Exception: self.p.kill()

def board_after(E, moves):
    b, _ = E.parse_fen(E.START_FEN)
    for u in moves:
        f, t = E.uci_to_move(u); b[t] = b[f]; b[f] = None
    return b

def book_move(E, book, board, seen):
    """查库判据照 cengine 红书/黑库：合法 + 不走进已见局面。命中返回 uci，否则 None。"""
    uci = book.get(E.to_fen(board, 'r'))
    if uci is None: return None
    bm = E.uci_to_move(uci)
    if bm not in E.legal_moves(board, 'r'): return None
    cap = board[bm[1]]; board[bm[1]] = board[bm[0]]; board[bm[0]] = None
    repeat = bool(seen) and E.to_fen(board, 'b') in seen
    board[bm[0]] = board[bm[1]]; board[bm[1]] = cap
    return None if repeat else uci

def play_from(E, cengine, history, arm, book, opp_bin, nodes=GAME_NODES,
              movetime=OPP_MOVETIME_MS, max_plies=240):
    """从 history 走完的局面续下，咱执红。arm='book' 查库+搜索，'search' 纯搜索。

    银行语义照 r43_book.py：两臂起点余额都清零，书着不进银行（查库在
    引擎外头，根本碰不到记账），搜索手的余额在局内自然带下去。
    """
    eng = cengine.Engine(**engine_kwargs(nodes)); eng._bank = 0
    opp = Opp(opp_bin)
    moves, log, seen, no_cap = [], [], {}, 0
    result, reason, t0 = 'draw', '步数上限', time.time()
    book_moves = search_moves = 0; first_our = None
    try:
        while len(moves) < max_plies:
            turn = 'r' if len(moves) % 2 == 0 else 'b'
            board = board_after(E, moves)
            legal = E.legal_moves(board, turn)
            if not legal:
                result = 'black_win' if turn == 'r' else 'red_win'
                reason = '绝杀' if E.in_check(board, turn) else '困毙'; break
            key = E.to_fen(board, turn)
            seen[key] = seen.get(key, 0) + 1
            if seen[key] >= 3: result, reason = 'draw', '三次重复'; break
            if no_cap >= 60: result, reason = 'draw', '60步无吃子'; break
            tele = None
            if len(moves) < len(history):
                uci, src = history[len(moves)], 'history'
            elif turn == 'r':
                uci = book_move(E, book, board, set(seen)) if arm == 'book' else None
                if uci:
                    src = 'book'; book_moves += 1
                    tele = {'book': True, 'nodes': 0, 'bank_after': eng._bank}
                else:
                    src = 'search'; search_moves += 1
                    mv, score = eng.best_move(list(board), 'r', seen=set(seen), max_nodes=0)
                    if mv is None: raise RuntimeError('引擎有合法着却没给着')
                    uci = cengine.move_to_uci(mv); st = eng.last_stats
                    tele = {'book': False, 'score_stm': score,
                            **{k: st.get(k) for k in ('completed_depth','seconds','nodes',
                               'bank_after','bank_extended','root_source')}}
                if first_our is None: first_our = uci
            else:
                uci, src = opp.move(moves, movetime), 'opp'
            mv = E.uci_to_move(uci)
            if mv not in legal:
                result = 'black_win' if turn == 'r' else 'red_win'
                reason = f'非法着 {uci} ({src})'; break
            e = {'ply': len(moves) + 1, 'side': turn, 'move': uci, 'src': src,
                 'piece': board[mv[0]], 'capture': board[mv[1]]}
            if tele is not None: e['telemetry'] = tele
            log.append(e); no_cap = 0 if board[mv[1]] else no_cap + 1; moves.append(uci)
    finally:
        opp.close()
    return {'arm': arm, 'result': result, 'reason': reason,
            'our_score': {'red_win': 1.0, 'draw': 0.5, 'black_win': 0.0}[result],
            'plies': len(moves), 'start_ply': len(history) + 1, 'moves': moves, 'log': log,
            'book_moves': book_moves, 'search_moves': search_moves,
            'first_our_move': first_our, 'bank_end': eng._bank,
            'nodes_total': sum((e.get('telemetry') or {}).get('nodes') or 0 for e in log),
            'seconds': round(time.time() - t0, 1)}
