#!/usr/bin/env python3
"""合理带第二步 · 从任意局面起下的完整对局配对 runner（三臂）。

口径全部抄阶段5 / 开局补丁赛的 run_match_r35.py，不另发明：
- 我方：新默认 C（opening-repo 现成 cengine，opening_patch=False 显式关，
  节点预算 6,049,792，depth99/tt flat/mate_scan/use_book/tmfix/qsfix），
  开跑前验 sha256 + kwargs 回读 + 指纹 [85393, 37806, 108504]，不对拒跑；
- 对手：T=70 温度模拟，Pikafish MultiPV=8/depth10/Threads1/Hash128，
  softmax 权重 exp(-max(0,best-cp)/70)，候选 <=1 时不抽随机数
  （run_match_r35.Opp.bestmove 逐字口径）；
- 终局裁判：无合法着=绝杀/困毙、三次重复和、60 步无吃子（半步计，
  同旧 runner 的 no_cap>=60）、总半步 240 上限和、非法着判负。

三臂只差第一手，之后一律自由下完整局：
  PAT 强制 best_d30 / CTL 引擎自由选着 / PLA 强制 jobs 里给的安慰剂着。
种子配对：seed 只由 (seed_base, candidate_index, game_index) 定，与臂无关，
所以同局号三臂的对手随机流同起点（棋一分叉，抽签消费自然分叉，这是
配对的本意，不是 bug）。

局面喂法（重复历史是这里最容易出错的地方）：
- 有 path（本轮 14 个全有）：从开局重放 path，逐个前缀局面计入 seen、
  no_cap 按吃子重算；重放终点 FEN 必须等于候选 fen，不等硬停。对手走
  `position startpos moves <全谱>`，与阶段5 一模一样，皮卡鱼和咱引擎
  看到的重复历史都是真的。
- 只有 fen：seen 取 history_fens（没有就空，并在棋谱里记 history_missing），
  no_cap 取字段（默认 0）；对手走 `position fen ... moves <后续>`。
咱引擎每手收 seen=set(seen)（含起点之前的局面），同阶段5。

分片：工作单元 = (候选, 局号)，一个单元把该候选的全部臂下完，所以
丢一个分片丢的是整对，不会丢单臂。单元按 (候选序, 局号) 排好后
i % shard_total == shard_index 分片。

用法：
  ENGINE_DIR=<仓库根> python3 run_paired.py --jobs jobs.json \
      --shard 0 --shards 3 --pool 2 --out-dir out
  --attest-only 只验身；--dry-run 只列本片单元不下棋（也不需要皮卡鱼）。
棋谱逐局落盘 band2-<cid>-<ARM>-game-<idx>.json（已存在就跳过，可断点续跑），
分片汇总 shard<k>of<n>.json。
"""
import argparse, hashlib, json, math, os, random, subprocess, sys, time
from multiprocessing import Pool

BASE = os.path.dirname(os.path.abspath(__file__))
ENGINE_DIR = os.environ.get('ENGINE_DIR') or (
    os.getcwd() if os.path.exists(os.path.join(os.getcwd(), 'cengine.py'))
    else os.path.join(BASE, '..', 'opening-repo'))
ENGINE_DIR = os.path.abspath(ENGINE_DIR)
sys.path.insert(0, ENGINE_DIR)

# --- 新默认 C 的登记值，抄 match_manifest_r41_op.json 的 CTL 臂 ---
KWARGS = {'depth': 99, 'time_limit': None, 'tt_mode': 'flat',
          'mate_scan': True, 'use_book': True, 'node_budget': 6049792,
          'tmfix': True, 'qsfix': True, 'lazyeval': False,
          'opening_patch': False}
MAX_NODES = 6049792
SHA256 = {
    'cengine.py': '7cc7ca8c3853d19efd250c84b98d24d6cfaf1efafe9e0e0848fdec111c917241',
    'csearch.c': 'ce201a001966fe702cc15153a0868cafe06a5697e16d27f1df4dcc316c964590',
    'eval_c.c': 'f6ad9108f978659cd7748df6dc077877ed4c17c1d3160189268de1989aaa5d7d',
    'eval_tables.h': '81cb2db104513271831e3819afc80de58488413502853d4153800fcd47130589',
    'cboard.c': 'f6f53bb840944e2b2dac853bea5084779cf75086320ca6ff1c9a30afff01e9f9',
    'zobrist_tables.h': '401bc539920e834b3efb336da5245f83bebb4365d2fa3482fba3004f314c91eb',
}
FINGERPRINT = {'depth': 5, 'nodes': [85393, 37806, 108504], 'positions': [
    'rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C5C1/9/RNBAKABNR w',
    'r1bakab1r/9/1cn4c1/p1p1p1p1p/9/9/P1P1P1P1P/1C2C4/9/RNBAKABNR w',
    'rnbakabnr/9/1c5c1/p1p1p1p1p/9/2P3P2/P3P3P/1C5C1/9/RNBAKABNR w']}
TEMP, OPP_DEPTH, OPP_MULTIPV = 70.0, 10, 8
ARMS = ('PAT', 'CTL', 'PLA')
CFG = {}          # main 里填，Pool fork 后各进程可见


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def attest():
    for rel, want in SHA256.items():
        got = sha256_of(os.path.join(ENGINE_DIR, rel))
        if got != want:
            print(f'ATTEST FAIL: {rel} sha256={got} != 登记 {want}。拒跑。', flush=True)
            sys.exit(4)
    import cengine as ev
    eng = ev.Engine(**KWARGS)
    readback = {k: getattr(eng, k, '<missing>') for k in KWARGS}
    if readback != KWARGS:
        print(f'ATTEST FAIL: kwargs 回读 {readback} != {KWARGS}。拒跑。', flush=True)
        sys.exit(4)
    nodes = []
    for fen in FINGERPRINT['positions']:
        board, turn = ev.parse_fen(fen)
        pk = dict(KWARGS)
        pk.update(depth=FINGERPRINT['depth'], time_limit=None,
                  mate_scan=False, use_book=False)
        e = ev.Engine(**pk)
        e.best_move(board, turn)
        nodes.append(e.last_stats['nodes'])
    if nodes != FINGERPRINT['nodes']:
        print(f'ATTEST FAIL: 指纹 {nodes} != {FINGERPRINT["nodes"]}。拒跑。', flush=True)
        sys.exit(5)
    print(f'ATTESTED 新默认C 指纹{nodes} kwargs={KWARGS} engine_dir={ENGINE_DIR}', flush=True)
    return {'engine_module': 'cengine', 'kwargs': KWARGS, 'max_nodes': MAX_NODES,
            'fingerprint_nodes': nodes, 'sha256': SHA256}


def seed_for(seed_base, cand_index, game_index):
    """臂无关的配对种子。games<1000、候选<100 时无碰撞。"""
    assert 0 <= game_index < 1000 and 0 <= cand_index < 100
    return seed_base + cand_index * 1000 + game_index


class Pika:
    """run_stage3_v514.Pika 的拷贝，只多支持 fen 起点（path 时逐字旧口径）。"""
    def __init__(self, multipv=OPP_MULTIPV):
        binary = os.environ.get('PIKAFISH') or os.path.join(
            ENGINE_DIR, 'Pikafish/src/pikafish')
        self.p = subprocess.Popen([binary], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True, bufsize=1,
                                  cwd=os.path.dirname(binary))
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
            if not line:
                raise RuntimeError('pikafish exited')
            lines.append(line.strip())
            if token in line:
                return lines

    def search(self, position_cmd, depth):
        self.send(position_cmd)
        self.send(f'go depth {depth}')
        lines = self.wait('bestmove')
        best = lines[-1].split()[1]
        cand, maxd = {}, -1
        for l in lines:
            if l.startswith('info depth') and ' score ' in l and ' pv ' in l:
                toks = l.split(); d = int(toks[2])
                mpv = int(toks[toks.index('multipv') + 1]) if 'multipv' in toks else 1
                si = toks.index('score'); stype, sval = toks[si + 1], int(toks[si + 2])
                cp = sval if stype == 'cp' else (10000 - abs(sval) * 10) * (1 if sval > 0 else -1)
                mv = l.split(' pv ', 1)[1].split()[0]
                if d > maxd:
                    maxd, cand = d, {}
                if d == maxd:
                    cand[mpv] = (cp, mv)
        return best, [cand[k] for k in sorted(cand)]

    def close(self):
        try:
            self.send('quit'); self.p.wait(timeout=5)
        except Exception:
            self.p.kill()


class Opp:
    def __init__(self, seed):
        self.rng = random.Random(seed)
        self.pika = Pika()

    def bestmove(self, position_cmd):
        best, cand = self.pika.search(position_cmd, OPP_DEPTH)
        if len(cand) <= 1:
            return best
        w = [math.exp(-max(0, cand[0][0] - cp) / TEMP) for cp, _ in cand]
        return self.rng.choices([m for _, m in cand], weights=w)[0]

    def close(self):
        self.pika.close()


def material(board):
    vals = {'R': 900, 'N': 450, 'C': 450, 'P': 100, 'A': 200, 'B': 200, 'K': 0}
    return sum(vals[p.upper()] * (1 if p.isupper() else -1) for p in board if p)


def start_state(ev, cand):
    """重放 path（或摆 fen），返回 (board, turn, seen, no_cap, moves, log, ply0, notes)。"""
    path = cand.get('path')
    if path:
        board, turn = ev.parse_fen(ev.START_FEN)
        seen, no_cap, log = {}, 0, []
        for i, uci in enumerate(path):
            key = ev.to_fen(board, turn)
            seen[key] = seen.get(key, 0) + 1
            move = ev.uci_to_move(uci)
            if move not in ev.legal_moves(board, turn):
                raise SystemExit(f"HARD ERROR {cand['candidate_id']}: path 第{i+1}手 {uci} 非法")
            piece, cap = board[move[0]], board[move[1]]
            log.append({'ply': i + 1, 'side': turn, 'move': uci, 'piece': piece,
                        'capture': cap, 'prefix': True})
            board[move[1]] = board[move[0]]; board[move[0]] = None
            no_cap = 0 if cap else no_cap + 1
            turn = 'b' if turn == 'r' else 'r'
        got = ev.to_fen(board, turn)
        if got != cand['fen']:
            raise SystemExit(f"HARD ERROR {cand['candidate_id']}: path 重放终点 {got!r} "
                             f"!= 候选 fen {cand['fen']!r}，拒跑（历史或局面有一个是假的）")
        return board, turn, seen, no_cap, list(path), log, len(path), {}
    board, turn = ev.parse_fen(cand['fen'])
    seen = {}
    for f in cand.get('history_fens') or []:
        seen[f] = seen.get(f, 0) + 1
    ply0 = int(cand.get('ply', 1)) - 1
    notes = {} if cand.get('history_fens') else {'history_missing': True}
    return board, turn, seen, int(cand.get('no_cap', 0)), [], [], ply0, notes


def forced_move(cand, arm):
    if arm == 'PAT':
        return cand['best_d30']
    if arm == 'PLA':
        if not cand.get('placebo_move'):
            raise SystemExit(f"HARD ERROR {cand['candidate_id']}: PLA 臂没给安慰剂着")
        return cand['placebo_move']
    return None


def play_game(cand, arm, game_index):
    import cengine as ev
    cid = cand['candidate_id']
    fn = os.path.join(CFG['out_dir'], f'band2-{cid}-{arm}-game-{game_index}.json')
    if os.path.exists(fn):
        return json.load(open(fn))
    seed = seed_for(CFG['seed_base'], cand['candidate_index'], game_index)
    board, turn0, seen, no_cap, moves, log, ply0, notes = start_state(ev, cand)
    ours_color = cand['engine_color']
    forced = forced_move(cand, arm)
    if forced and turn0 != ours_color:
        raise SystemExit(f'HARD ERROR {cid}: 起点轮到 {turn0}、我方是 {ours_color}，'
                         f'强制着 {forced} 是针对起点局面算的，不能挪到后面用')
    pika = Opp(seed)
    ours = ev.Engine(**KWARGS)
    result, reason = 'draw', '步数上限'
    first_our_move = None
    t0 = time.time()
    try:
        while ply0 + (len(moves) - len(cand.get('path') or [])) < 240:
            suffix_n = len(moves) - len(cand.get('path') or [])
            turn = turn0 if suffix_n % 2 == 0 else ('b' if turn0 == 'r' else 'r')
            legal = ev.legal_moves(board, turn)
            if not legal:
                result = 'black_win' if turn == 'r' else 'red_win'
                reason = '绝杀' if ev.in_check(board, turn) else '困毙'
                break
            key = ev.to_fen(board, turn)
            seen[key] = seen.get(key, 0) + 1
            if seen[key] >= 3:
                result, reason = 'draw', '三次重复'; break
            if no_cap >= 60:
                result, reason = 'draw', '60步无吃子'; break
            tele = None
            is_first = suffix_n == 0
            if is_first and forced:
                uci = forced
                tele = {'forced': True, 'arm': arm}
            elif turn == ours_color:
                move, _ = ours.best_move(board, turn, seen=set(seen),
                                         max_nodes=MAX_NODES)
                st = ours.last_stats
                tele = {'completed_depth': st.get('completed_depth'),
                        'seconds': st.get('seconds'), 'nodes': st.get('nodes'),
                        'book': bool(st.get('book'))}
                uci = ev.move_to_uci(move)
            else:
                if cand.get('path'):
                    cmd = 'position startpos moves ' + ' '.join(moves)
                else:
                    cmd = f"position fen {cand['fen']}" + (
                        ' moves ' + ' '.join(moves) if moves else '')
                uci = pika.bestmove(cmd)
            move = ev.uci_to_move(uci)
            if move not in legal:
                if is_first and forced:
                    raise SystemExit(f'HARD ERROR {cid} {arm}: 强制着 {uci} 在起点非法，'
                                     f'这是管线/数据错误，不许记成一盘负局')
                result = 'black_win' if turn == 'r' else 'red_win'
                reason = f'非法着 {uci}'; break
            if turn == ours_color and first_our_move is None:
                first_our_move = uci
            piece, cap = board[move[0]], board[move[1]]
            entry = {'ply': ply0 + suffix_n + 1, 'side': turn, 'move': uci,
                     'piece': piece, 'capture': cap,
                     'our_eval_red_before': ev.evaluate(board),
                     'material_red_before': material(board),
                     'in_check_before': ev.in_check(board, turn)}
            if tele is not None:
                entry['telemetry'] = tele
            log.append(entry)
            board[move[1]] = board[move[0]]; board[move[0]] = None
            no_cap = 0 if cap else no_cap + 1
            moves.append(uci)
    finally:
        pika.close()
    score = 1.0 if result == ('red_win' if ours_color == 'r' else 'black_win') \
        else 0.5 if result == 'draw' else 0.0
    g = {'candidate_id': cid, 'candidate_index': cand['candidate_index'],
         'arm': arm, 'game_index': game_index, 'seed': seed,
         'seed_base': CFG['seed_base'], 'run_id': CFG['run_id'],
         'fen': cand['fen'], 'path': cand.get('path'), 'start_ply': ply0 + 1,
         'our_color': 'red' if ours_color == 'r' else 'black',
         'played': cand.get('played'), 'best_d30': cand.get('best_d30'),
         'placebo_move': cand.get('placebo_move'), 'forced_move': forced,
         'first_our_move': first_our_move,
         'ctl_matches_played': (first_our_move == cand.get('played'))
         if arm == 'CTL' else None,
         'opponent': {'temp': TEMP, 'multipv': OPP_MULTIPV, 'depth': OPP_DEPTH},
         'arm_report': CFG['arm_report'], 'result': result, 'reason': reason,
         'score': score, 'plies': ply0 + len(moves) - len(cand.get('path') or []),
         'suffix_plies': len(moves) - len(cand.get('path') or []),
         'moves': moves, 'log': log, 'seconds': round(time.time() - t0, 1), **notes}
    tmp = fn + f'.tmp{os.getpid()}'
    with open(tmp, 'w') as f:
        json.dump(g, f, ensure_ascii=False)
    os.replace(tmp, fn)
    print(f"{cid} {arm} #{game_index} seed={seed} 首手{first_our_move}: "
          f"{result} {reason} {g['plies']}plies {g['seconds']}s", flush=True)
    return g


def play_unit(job):
    # 分片按单元（整对不拆片），片内按单局并行——不然 3 个单元/2 核
    # 有一个核下完 1 个单元就闲着，墙钟白翻倍
    cand, arm, game_index = job
    return play_game(cand, arm, game_index)


def units_for(jobs, shard, shards):
    units = [(c, i) for c in jobs['candidates'] for i in range(c['games'])]
    return units, [u for k, u in enumerate(units) if k % shards == shard]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--jobs', required=True)
    ap.add_argument('--shard', type=int, default=0)
    ap.add_argument('--shards', type=int, default=1)
    ap.add_argument('--pool', type=int, default=2)
    ap.add_argument('--out-dir', default='band2-out')
    ap.add_argument('--attest-only', action='store_true')
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()
    jobs = json.load(open(a.jobs))
    all_units, mine = units_for(jobs, a.shard, a.shards)
    print(f"run={jobs['run_id']} 候选{len(jobs['candidates'])} 单元{len(all_units)} "
          f"总局{sum(c['games']*len(c['arms']) for c in jobs['candidates'])} "
          f"本片 {a.shard}/{a.shards} 单元{len(mine)} "
          f"局{sum(len(c['arms']) for c,_ in mine)}", flush=True)
    for c in jobs['candidates']:
        print(f"  {c['candidate_id']} arms={c['arms']} games/arm={c['games']} "
              f"played={c.get('played')} best_d30={c.get('best_d30')} "
              f"placebo={c.get('placebo_move')} path={c.get('path')}", flush=True)
    if a.dry_run:
        print('dry-run 单元:', [(c['candidate_id'], i) for c, i in mine])
        return
    report = attest()
    if a.attest_only:
        # 顺手验起点：path 重放对得上 fen、强制着合法
        import cengine as ev
        for c in jobs['candidates']:
            board, turn, seen, no_cap, *_ = start_state(ev, c)
            legal = {ev.move_to_uci(m) for m in ev.legal_moves(board, turn)}
            for arm in c['arms']:
                fm = forced_move(c, arm)
                if fm and fm not in legal:
                    raise SystemExit(f"HARD ERROR {c['candidate_id']} {arm} 强制着 {fm} 非法")
            print(f"  起点OK {c['candidate_id']} turn={turn} seen={len(seen)} no_cap={no_cap} "
                  f"合法着{len(legal)}", flush=True)
        print('ATTEST-ONLY OK')
        return
    os.makedirs(a.out_dir, exist_ok=True)
    CFG.update(seed_base=int(jobs['seed_base']), run_id=jobs['run_id'],
               out_dir=a.out_dir, arm_report=report)
    t0 = time.time()
    flat = [(c, arm, i) for c, i in mine for arm in c['arms']]
    with Pool(a.pool) as pool:
        games = pool.map(play_unit, flat)
    games.sort(key=lambda g: (g['candidate_id'], g['arm'], g['game_index']))
    out = os.path.join(a.out_dir, f'shard{a.shard}of{a.shards}.json')
    with open(out, 'w') as f:
        json.dump({'run_id': jobs['run_id'], 'shard': a.shard, 'shards': a.shards,
                   'games': games}, f, ensure_ascii=False)
    for c in jobs['candidates']:
        for arm in c['arms']:
            gs = [g for g in games if g['candidate_id'] == c['candidate_id'] and g['arm'] == arm]
            if gs:
                w = sum(g['score'] == 1 for g in gs); d = sum(g['score'] == .5 for g in gs)
                print(f"{c['candidate_id']} {arm} 本片{len(gs)}局 {w}胜{d}和{len(gs)-w-d}负",
                      flush=True)
    print(f'SHARD {a.shard}/{a.shards} done {len(games)}局 '
          f'{round(time.time()-t0)}s -> {out}', flush=True)


if __name__ == '__main__':
    main()
