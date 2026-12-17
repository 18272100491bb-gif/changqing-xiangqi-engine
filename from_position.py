#!/usr/bin/env python3
"""r41 合理带第二步 · 「从任意局面起下」管线（筛选段与配对段共用）。

口径全部抄现成的，一处都不重写：
- 我方引擎：cengine 新默认，kwargs 与 match_manifest_r41_op.json 的 CTL 臂
  逐项相同（opening_patch=False，节点预算 6,049,792，max_nodes 显式传）。
  attest_engine() 照 run_match_r35.py 的法子验明正身：文件 sha256（仓库里
  有清单就比对）+ kwargs 回读 + 三局面定深 5 指纹 [85393, 37806, 108504]，
  不符直接拒跑。
- 对手：run_match_r35.py 的 Opp + run_stage3_v514.py 的 Pika，逐字搬过来
  （MultiPV=8、depth=10、softmax T=70、rng=random.Random(seed)、
  候选 ≤1 时不抽随机数）。每局新开一个皮卡鱼进程，跟原运行器一样。
- 裁判：run_match_r35.py 的循环次序——先查无合法着（绝杀/困毙），再给
  当前局面 seen 计数、查三次重复，再查 60 步无吃子，然后才走棋。
  总半步上限 240（含 path），跟原运行器一样。

重复历史怎么喂（这管线的关键，别改）：
- 局面用 path（从开局到候选局面的完整着法表）定义，不用裸 FEN。
  回放 path 时，每一步走棋前的局面都按原运行器的次序进 seen 计数，
  no_cap 也一路数下来；进了主循环，当前局面照常在循环头计数。
  这样引擎拿到的 seen 集合、裁判的重复计数，都跟「这局棋真从开局
  下到这儿」一模一样。
- 对手皮卡鱼始终收 `position startpos moves <全程着法>`（原运行器
  就是这么喂的），所以它搜索里的重复判定也带着 path 的历史。

接口（第二段配对赛直接 import 这个文件）：
    play_from_path(path, our_color='b', seed=..., forced_first=None,
                   plies_after_first=10)   # 筛选段：首手 + 其后 10 半步
    play_from_path(path, our_color='b', seed=..., forced_first='h7e7',
                   plies_after_first=None) # 配对段：强制首手，打满全场
  forced_first=None 表示首手让引擎自由选（CTL）；给 UCI 字符串就是
  强制那一手（PAT 的 best_d30、安慰剂的随机合理棋都走这条）。
  配对的同种子：两臂传同一个 seed，rng 都在候选局面处起流，首手
  不管强制还是自由都不抽随机数，所以对手的第一抽在两臂对齐。
  返回 dict：moves（全程含 path）、new_moves、log（逐新手：ply/side/
  move/capture/forced/遥测）、result/reason、complete（截断模式下是否
  下满了要的半步数；没下满说明窗口内终局/重复，分析端必须记账）。

扫分：scan_fens_d16() 逐字照 band-step1/scan_pat.py 的干净协议
（Threads 1、Hash 128、每局面 ucinewgame+Clear Hash+isready、
go depth 16、取最深 info、mate 编码同前）。

环境：ENGINE_REPO 指向引擎仓库（默认本文件所在目录，CI 里脚本就放在
仓库根）；PIKAFISH 指向皮卡鱼二进制（默认 ENGINE_REPO/Pikafish/src/pikafish）。
"""
import hashlib, json, math, os, random, subprocess, sys, time

ENGINE_REPO = os.environ.get(
    'ENGINE_REPO', os.path.dirname(os.path.abspath(__file__)))
PIKAFISH = os.environ.get(
    'PIKAFISH', os.path.join(ENGINE_REPO, 'Pikafish/src/pikafish'))
if ENGINE_REPO not in sys.path:
    sys.path.insert(0, ENGINE_REPO)
import cengine as ev  # noqa: E402

# match_manifest_r41_op.json CTL 臂逐项照抄
ENGINE_KWARGS = {'depth': 99, 'time_limit': None, 'tt_mode': 'flat',
                 'mate_scan': True, 'use_book': True,
                 'node_budget': 6049792, 'tmfix': True, 'qsfix': True,
                 'lazyeval': False, 'opening_patch': False}
MAX_NODES = 6049792
FINGERPRINT = {
    'depth': 5,
    'positions': [
        'rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C5C1/9/RNBAKABNR w',
        'r1bakab1r/9/1cn4c1/p1p1p1p1p/9/9/P1P1P1P1P/1C2C4/9/RNBAKABNR w',
        'rnbakabnr/9/1c5c1/p1p1p1p1p/9/2P3P2/P3P3P/1C5C1/9/RNBAKABNR w'],
    'nodes': [85393, 37806, 108504]}


def _sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def attest_engine():
    """run_match_r35.py attest 的同法复刻（CTL 臂）。全过返回报告，不符抛错。"""
    report = {'engine_module': 'cengine', 'kwargs': ENGINE_KWARGS,
              'max_nodes': MAX_NODES}
    man_path = os.path.join(ENGINE_REPO, 'match_manifest_r41_op.json')
    if os.path.exists(man_path):
        spec = json.load(open(man_path))['arms']['CTL']
        assert spec['kwargs'] == ENGINE_KWARGS, 'kwargs 与清单 CTL 臂对不上'
        assert spec['fingerprint'] == FINGERPRINT, '指纹定义与清单对不上'
        got = _sha256(os.path.join(ENGINE_REPO, 'cengine.py'))
        assert got == spec['engine_file_sha256'], f'cengine.py sha {got}'
        report['engine_file_sha256'] = got
        extra = {}
        for rel, want in spec['extra_files_sha256'].items():
            g = _sha256(os.path.join(ENGINE_REPO, rel))
            assert g == want, f'{rel} sha {g} != {want}'
            extra[rel] = g
        report['extra_files_sha256'] = extra
    eng = ev.Engine(**ENGINE_KWARGS)
    readback = {k: getattr(eng, k, '<missing>') for k in ENGINE_KWARGS}
    assert readback == ENGINE_KWARGS, f'kwargs 回读 {readback}'
    nodes = []
    for fen in FINGERPRINT['positions']:
        board, turn = ev.parse_fen(fen)
        kw = dict(ENGINE_KWARGS)
        kw.update(depth=FINGERPRINT['depth'], time_limit=None,
                  mate_scan=False, use_book=False)
        e = ev.Engine(**kw)
        e.best_move(board, turn)
        nodes.append(e.last_stats['nodes'])
    assert nodes == FINGERPRINT['nodes'], f'指纹 {nodes} != {FINGERPRINT["nodes"]}'
    report['fingerprint_nodes'] = nodes
    print(f"ATTESTED {json.dumps(report, ensure_ascii=False)}", flush=True)
    return report


class Pika:
    """run_stage3_v514.py 的 Pika 逐字搬运（只把二进制路径改成可配）。"""
    def __init__(self, multipv=1):
        self.p = subprocess.Popen([PIKAFISH], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True,
                                  bufsize=1, cwd=os.path.dirname(PIKAFISH))
        self.send('uci'); self.wait('uciok')
        self.send('setoption name Threads value 1')
        self.send('setoption name Hash value 128')
        self.send(f'setoption name MultiPV value {multipv}')
        self.send('isready'); self.wait('readyok')
    def send(self, s):
        self.p.stdin.write(s + '\n'); self.p.stdin.flush()
    def wait(self, token):
        lines = []
        while True:
            line = self.p.stdout.readline()
            if not line: raise RuntimeError('pikafish exited')
            lines.append(line.strip())
            if token in line: return lines
    def search(self, moves, depth, searchmove=None):
        pos = 'position startpos' + (' moves ' + ' '.join(moves) if moves else '')
        self.send(pos)
        self.send(f'go depth {depth}' + (f' searchmoves {searchmove}' if searchmove else ''))
        lines = self.wait('bestmove')
        best = lines[-1].split()[1]
        score, pv, cand, maxd = None, [], {}, -1
        for l in lines:
            if l.startswith('info depth') and ' score ' in l and ' pv ' in l:
                toks = l.split(); d = int(toks[2])
                mpv = int(toks[toks.index('multipv') + 1]) if 'multipv' in toks else 1
                si = toks.index('score'); stype, sval = toks[si+1], int(toks[si+2])
                cp = sval if stype == 'cp' else (10000 - abs(sval)*10) * (1 if sval > 0 else -1)
                mv = l.split(' pv ', 1)[1].split()[0]
                if d > maxd: maxd, cand = d, {}
                if d == maxd:
                    cand[mpv] = (cp, mv)
                    if mpv == 1:
                        score = {'type': stype, 'value': sval}
                        pv = l.split(' pv ', 1)[1].split()
        return best, score, pv, [cand[k] for k in sorted(cand)]
    def close(self):
        try:
            self.send('quit'); self.p.wait(timeout=5)
        except Exception:
            self.p.kill()


class Opp:
    """run_match_r35.py 的 Opp（温度模拟），参数显式化，默认 T=70 同阶段5/补丁赛。"""
    def __init__(self, seed, temp=70.0, multipv=8, depth=10):
        self.rng = random.Random(seed)
        self.temp = float(temp)
        self.depth = int(depth)
        self.pika = Pika(multipv=multipv)

    def bestmove(self, moves):
        best, score, pv, cand = self.pika.search(moves, self.depth)
        if len(cand) <= 1:
            return best
        w = [math.exp(-max(0, cand[0][0] - cp) / self.temp) for cp, _ in cand]
        return self.rng.choices([m for _, m in cand], weights=w)[0]

    def close(self):
        self.pika.close()


def board_after(moves):
    board, _ = ev.parse_fen(ev.START_FEN)
    for u in moves:
        f, t = ev.uci_to_move(u)
        board[t] = board[f]; board[f] = None
    return board


def fen_after(moves):
    return ev.to_fen(board_after(moves), 'r' if len(moves) % 2 == 0 else 'b')


def play_from_path(path, our_color='b', seed=0, forced_first=None,
                   plies_after_first=10, temp=70.0, multipv=8, opp_depth=10,
                   total_ply_cap=240, expect_fen=None):
    """从 path 定义的局面起下。首手必须是我方的（候选局面就是这么定的）。

    plies_after_first=N：首手之后再下 N 个半步就停（窗口内若终局/三次
    重复/60 步无吃子，提前停，complete=False，result/reason 照裁判记）。
    plies_after_first=None：打满全场，裁判规则与 run_match_r35.py 相同。
    """
    path = list(path)
    turn0 = 'r' if len(path) % 2 == 0 else 'b'
    assert turn0 == our_color, f'path 末端轮到 {turn0}，我方是 {our_color}'
    if expect_fen is not None:
        assert fen_after(path) == expect_fen, 'path 回放与候选 FEN 对不上'

    # 回放 path：seen 与 no_cap 按原运行器次序攒历史
    moves, seen, no_cap = [], {}, 0
    for uci in path:
        turn = 'r' if len(moves) % 2 == 0 else 'b'
        board = board_after(moves)
        assert ev.uci_to_move(uci) in ev.legal_moves(board, turn), \
            f'path 里有非法着 {uci} @ply{len(moves)+1}'
        key = ev.to_fen(board, turn)
        seen[key] = seen.get(key, 0) + 1
        no_cap = 0 if board[ev.uci_to_move(uci)[1]] else no_cap + 1
        moves.append(uci)
    seen_at_start = dict(seen)

    target_new = None if plies_after_first is None else 1 + plies_after_first
    pika = Opp(seed, temp=temp, multipv=multipv, depth=opp_depth)
    ours = ev.Engine(**ENGINE_KWARGS)
    log, result, reason = [], 'draw', '步数上限'
    t0 = time.time()
    try:
        while len(moves) < total_ply_cap:
            if target_new is not None and len(log) >= target_new:
                result, reason = 'window', f'窗口下满（首手+{plies_after_first}半步）'
                break
            turn = 'r' if len(moves) % 2 == 0 else 'b'
            board = board_after(moves)
            legal = ev.legal_moves(board, turn)
            if not legal:
                result = 'black_win' if turn == 'r' else 'red_win'
                reason = '绝杀' if ev.in_check(board, turn) else '困毙'
                break
            key = ev.to_fen(board, turn)
            seen[key] = seen.get(key, 0) + 1
            if seen[key] >= 3:
                result, reason = 'draw', '三次重复'
                break
            if no_cap >= 60:
                result, reason = 'draw', '60步无吃子'
                break
            ours_turn = turn == our_color
            tele, forced = None, False
            if not log and forced_first is not None:
                uci, forced = forced_first, True
            elif ours_turn:
                move, _ = ours.best_move(board, turn, seen=set(seen),
                                         max_nodes=MAX_NODES)
                st = ours.last_stats
                tele = {'completed_depth': st.get('completed_depth'),
                        'seconds': st.get('seconds'),
                        'nodes': st.get('nodes'),
                        'book': bool(st.get('book'))}
                uci = ev.move_to_uci(move)
            else:
                uci = pika.bestmove(moves)
            move = ev.uci_to_move(uci)
            if move not in legal:
                result = 'black_win' if turn == 'r' else 'red_win'
                reason = f'非法着 {uci}'
                break
            entry = {'ply': len(moves) + 1, 'side': turn, 'move': uci,
                     'piece': board[move[0]], 'capture': board[move[1]],
                     'forced': forced,
                     'in_check_before': ev.in_check(board, turn)}
            if tele is not None:
                entry['telemetry'] = tele
            log.append(entry)
            no_cap = 0 if board[move[1]] else no_cap + 1
            moves.append(uci)
        else:
            if target_new is not None and len(log) >= target_new:
                result, reason = 'window', f'窗口下满（首手+{plies_after_first}半步）'
    finally:
        pika.close()
    return {'path': path, 'moves': moves,
            'new_moves': [e['move'] for e in log], 'log': log,
            'our_color': our_color, 'seed': seed, 'temp': float(temp),
            'forced_first': forced_first,
            'plies_after_first': plies_after_first,
            'complete': target_new is None or len(log) >= target_new,
            'result': result, 'reason': reason,
            'seen_at_start': seen_at_start,
            'seconds': round(time.time() - t0, 1)}


class PFishScan:
    """band-step1/scan_pat.py 的 PFish 逐字搬运（d16 干净协议）。"""
    def __init__(self):
        self.p = subprocess.Popen([PIKAFISH], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True,
                                  bufsize=1, cwd=os.path.dirname(PIKAFISH))
        self.send('uci'); self.wait('uciok')
        self.send('setoption name Threads value 1')
        self.send('setoption name Hash value 128')
        self.send('isready'); self.wait('readyok')
    def send(self, s): self.p.stdin.write(s + '\n'); self.p.stdin.flush()
    def wait(self, t):
        while True:
            l = self.p.stdout.readline()
            if not l: raise RuntimeError('pf exited')
            if t in l: return l
    def eval(self, fen):
        self.send('ucinewgame'); self.send('setoption name Clear Hash')
        self.send('isready'); self.wait('readyok')
        self.send(f'position fen {fen}'); self.send('go depth 16')
        cp = mate = None; best = None; pv = []; ld = 0; nodes = None
        while True:
            l = self.p.stdout.readline()
            if not l: raise RuntimeError('pf mid')
            if l.startswith('info') and ' score ' in l:
                a = l.split()
                try:
                    d = int(a[a.index('depth')+1]); i = a.index('score')
                    k = a[i+1]; v = int(a[i+2])
                except Exception: continue
                if d >= ld:
                    ld = d; cp, mate = (v, None) if k == 'cp' else (None, v)
                    pv = a[a.index('pv')+1:][:8] if 'pv' in a else []
                    nodes = int(a[a.index('nodes')+1]) if 'nodes' in a else None
            if l.startswith('bestmove'):
                best = l.split()[1] if len(l.split()) > 1 else '(none)'; break
        side = fen.split()[1]
        if mate is not None:
            v = (100000-abs(mate)*100)*(1 if mate > 0 else -1) if mate else -100000
        else:
            v = cp or 0
        return {'fen': fen, 'red_cp': v if side == 'w' else -v,
                'mate_stm': mate, 'bestmove': best, 'pv': pv,
                'depth': ld, 'nodes': nodes}
    def close(self):
        try:
            self.send('quit'); self.p.wait(timeout=5)
        except Exception:
            self.p.kill()


def _scan_chunk(fens):
    pf = PFishScan()
    try:
        return [pf.eval(f) for f in fens]
    finally:
        pf.close()


def scan_fens_d16(fens, pool=None):
    """去重后 d16 扫分，返回 {fen: 记录}。pool 给 multiprocessing.Pool 就并行。"""
    fens = sorted(set(fens))
    if pool is None or len(fens) < 8:
        recs = _scan_chunk(fens)
    else:
        n = pool._processes
        chunks = [fens[i::n] for i in range(n)]
        recs = [r for part in pool.map(_scan_chunk, chunks) for r in part]
    return {r['fen']: r for r in recs}
