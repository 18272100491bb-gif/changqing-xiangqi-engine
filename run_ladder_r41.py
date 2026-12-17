#!/usr/bin/env python3
"""第41轮天梯快信号运行器：现行默认（rootfix 开）vs 皮卡鱼官方 UCI_Elo 1800，100 局。

由 run_calib_ucielo_r41.py（上次 200 局标定 r41-ucielo1800-C，Actions
49986928625）同法派生，对局逻辑一字未动：开局书 match_runner.OPENINGS
四首着 idx%4 轮换、首着强制；裁决 240 半步上限/三次重复和/60 步无吃子和/
非法着判负/无合法着按绝杀困毙判负；我方节点预算 6,049,792，皮卡鱼
Pikafish-2023-03-05 官方发布版 Threads1/Hash128/UCI_LimitStrength=true/
UCI_Elo=1800、movetime 1000ms/步。改动只有三处：清单与臂名、产物目录
OUT_DIR（分片隔离）、本注释。开赛前双向验明正身同旧（我方文件 sha +
kwargs 回读含 rootfix 开关 + 指纹；对手二进制/NNUE sha + uci 限强选项
回显），指纹分不开开关，行为检查在 preflight_ladder_r41.py 单独把关。

seed 只落盘不被消费（同上次）：我方确定性，新局来自对手限强内部随机。
用法同旧：MODE=attest|play COLOR MANIFEST GAMES SHARD_INDEX/SHARD_TOTAL
POOL_SIZE OUT_DIR。ARM 固定 ROOTFIX。
"""
import hashlib, importlib, json, os, subprocess, sys, time
from multiprocessing import Pool

BASE = os.path.dirname(os.path.abspath(__file__))
MANIFEST_PATH = os.environ.get('MANIFEST', 'match_manifest_ladder_r41.json')
ARM = 'COMBO'
COLOR = os.environ.get('COLOR', 'red')
MODE = os.environ.get('MODE', 'attest')

with open(os.path.join(BASE, MANIFEST_PATH)) as f:
    MANIFEST = json.load(f)

PREFIX = MANIFEST.get('file_prefix', 'gl41')
# 分片产物隔离：每片写自己的目录，上传不走裸通配。
OUT_DIR = os.path.join(BASE, os.environ.get('OUT_DIR', '.'))
os.makedirs(OUT_DIR, exist_ok=True)
SPEC = MANIFEST['arms'][ARM]
OPP = MANIFEST['opponent']
assert OPP['type'] == 'pikafish_uci_elo'


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def attest(spec):
    """我方验明正身：文件哈希 + 配置回读 + 行为指纹（同 run_match_r35）。"""
    mod_name = spec['engine_module']
    mod_file = os.path.join(BASE, mod_name + '.py')
    digest = sha256_of(mod_file)
    if digest != spec['engine_file_sha256']:
        print(f'ATTEST FAIL [{ARM}]: sha256 of {mod_name}.py is {digest}, '
              f'manifest says {spec["engine_file_sha256"]}. Refusing.',
              flush=True)
        sys.exit(4)
    ev = importlib.import_module(mod_name)
    extra = {}
    for rel, want in spec.get('extra_files_sha256', {}).items():
        got = sha256_of(os.path.join(BASE, rel))
        if got != want:
            print(f'ATTEST FAIL [{ARM}]: sha256 of {rel} is {got}, '
                  f'manifest says {want}. Refusing.', flush=True)
            sys.exit(4)
        extra[rel] = got
    eng = ev.Engine(**spec['kwargs'])
    readback = {}
    for k in spec['kwargs']:
        readback[k] = getattr(eng, k, '<missing>')
    if readback != spec['kwargs']:
        print(f'ATTEST FAIL [{ARM}]: config readback {readback} != '
              f'manifest kwargs {spec["kwargs"]}. Refusing.', flush=True)
        sys.exit(4)
    fp = spec['fingerprint']
    nodes = []
    for fen in fp['positions']:
        board, turn = ev.parse_fen(fen)
        probe_kwargs = dict(spec['kwargs'])
        probe_kwargs.update(depth=fp['depth'], time_limit=None,
                            mate_scan=False, use_book=False)
        e = ev.Engine(**probe_kwargs)
        e.best_move(board, turn)
        nodes.append(e.last_stats['nodes'])
    if nodes != fp['nodes']:
        print(f'ATTEST FAIL [{ARM}]: fingerprint nodes {nodes} != '
              f'manifest {fp["nodes"]}. Refusing.', flush=True)
        sys.exit(5)
    if spec['kwargs'].get('nnue_incremental'):
        c=ev.nnue_inc_counters()
        print(f'NNUE INC COUNTERS {c}',flush=True)
        if not c or sum(c.values() if isinstance(c,dict) else c)<=0:
            print('ATTEST FAIL: incremental counters zero',flush=True); sys.exit(5)
    report = {'arm': ARM, 'engine_module': mod_name,
              'engine_file_sha256': digest, 'kwargs': spec['kwargs'],
              'fingerprint_nodes': nodes}
    if extra:
        report['extra_files_sha256'] = extra
    print(f'ATTESTED [{ARM}] {json.dumps(report, ensure_ascii=False)}',
          flush=True)
    return report


def attest_opponent():
    """对手验明正身：二进制/NNUE 哈希 + uci 选项回显含限强两项。"""
    bin_path = os.path.join(BASE, OPP['binary'])
    nnue_path = os.path.join(BASE, OPP['nnue'])
    got_bin = sha256_of(bin_path)
    if got_bin != OPP['binary_sha256']:
        print(f'OPP ATTEST FAIL: binary sha256 {got_bin} != manifest '
              f'{OPP["binary_sha256"]}. Refusing.', flush=True)
        sys.exit(6)
    got_nnue = sha256_of(nnue_path)
    if got_nnue != OPP['nnue_sha256']:
        print(f'OPP ATTEST FAIL: nnue sha256 {got_nnue} != manifest '
              f'{OPP["nnue_sha256"]}. Refusing.', flush=True)
        sys.exit(6)
    p = subprocess.Popen([bin_path], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, text=True,
                         cwd=os.path.dirname(bin_path))
    p.stdin.write('uci\n')
    p.stdin.flush()
    names = []
    while True:
        line = p.stdout.readline()
        if not line:
            print('OPP ATTEST FAIL: engine died during uci.', flush=True)
            sys.exit(6)
        if line.startswith('option name '):
            names.append(line.split(' type ')[0][len('option name '):])
        if 'uciok' in line:
            break
    p.stdin.write('quit\n')
    p.stdin.flush()
    p.wait(timeout=5)
    for need in ('UCI_LimitStrength', 'UCI_Elo'):
        if need not in names:
            print(f'OPP ATTEST FAIL: option {need} missing from uci echo '
                  f'({names}). Refusing.', flush=True)
            sys.exit(6)
    report = {'release': OPP['release'], 'binary_sha256': got_bin,
              'nnue_sha256': got_nnue, 'options': OPP['options'],
              'movetime_ms': OPP['movetime_ms'],
              'uci_options_seen': names}
    print(f'OPP ATTESTED {json.dumps(report, ensure_ascii=False)}',
          flush=True)
    return report


ARM_REPORT = attest(SPEC)
OPP_REPORT = attest_opponent()

if MODE == 'attest':
    print(f'ATTEST-ONLY OK [{ARM}]')
    sys.exit(0)

# ---------------- play mode ----------------
ev = importlib.import_module(SPEC['engine_module'])
from match_runner import OPENINGS, classify  # noqa: E402
import run_stage3_v514 as s3  # noqa: E402


def atomic_dump(obj, fn):
    tmp = fn + f'.tmp{os.getpid()}'
    with open(tmp, 'w') as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, fn)


class OppElo:
    """皮卡鱼 Elo 档对手：常驻进程，限强选着全由其内部机制决定。"""

    def __init__(self):
        bin_path = os.path.join(BASE, OPP['binary'])
        self.p = subprocess.Popen([bin_path], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True,
                                  bufsize=1,
                                  cwd=os.path.dirname(bin_path))
        self.send('uci')
        self.wait('uciok')
        for k, v in OPP['options'].items():
            vv = ('true' if v is True else 'false' if v is False else v)
            self.send(f'setoption name {k} value {vv}')
        self.send('isready')
        self.wait('readyok')

    def send(self, s):
        self.p.stdin.write(s + '\n')
        self.p.stdin.flush()

    def wait(self, token):
        while True:
            line = self.p.stdout.readline()
            if not line:
                raise RuntimeError('pikafish exited')
            if token in line:
                return line

    def new_game(self):
        self.send('ucinewgame')
        self.send('isready')
        self.wait('readyok')

    def bestmove(self, moves):
        pos = 'position startpos'
        if moves:
            pos += ' moves ' + ' '.join(moves)
        self.send(pos)
        self.send(f"go movetime {int(OPP['movetime_ms'])}")
        line = self.wait('bestmove')
        return line.split()[1]

    def close(self):
        try:
            self.send('quit')
            self.p.wait(timeout=5)
        except Exception:
            self.p.kill()


def play_one(idx):
    fn = os.path.join(OUT_DIR, f'{PREFIX}-{ARM}-{COLOR}-game-{idx}.json')
    if os.path.exists(fn):
        return json.load(open(fn))
    opening = OPENINGS[idx % len(OPENINGS)]
    sb = int(MANIFEST['seed_base'])
    seed = sb + idx if COLOR == 'red' else sb + 400000 + idx
    pika = OppElo()
    pika.new_game()
    moves, log, seen, no_cap = [], [], {}, 0
    result, reason = 'draw', '步数上限'
    ours = ev.Engine(**SPEC['kwargs'])
    t0 = time.time()
    try:
        while len(moves) < 240:
            turn = 'r' if len(moves) % 2 == 0 else 'b'
            board = s3.board_after(moves)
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
            ours_turn = turn == ('r' if COLOR == 'red' else 'b')
            tele = None
            if len(moves) == 0:
                uci = opening
            elif ours_turn:
                if 'max_nodes' in SPEC:
                    move, _ = ours.best_move(board, turn,
                                             seen=set(seen),
                                             max_nodes=int(SPEC['max_nodes']))
                else:
                    move, _ = ours.best_move(board, turn, seen=set(seen))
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
            piece, cap = board[move[0]], board[move[1]]
            entry = {'ply': len(moves) + 1, 'side': turn, 'move': uci,
                     'piece': piece, 'capture': cap,
                     'our_eval_red_before': ev.evaluate(board),
                     'material_red_before': s3.material(board),
                     'in_check_before': ev.in_check(board, turn),
                     'tags': classify(board, move, turn, len(moves))
                     if ours_turn else []}
            if tele is not None:
                entry['telemetry'] = tele
            log.append(entry)
            no_cap = 0 if cap else no_cap + 1
            moves.append(uci)
    finally:
        pika.close()
    g = {'game_index': idx, 'opening': opening, 'our_color': COLOR,
         'opponent': OPP_REPORT, 'manifest_id': MANIFEST['match_id'],
         'arm_report': ARM_REPORT, 'seed': seed, 'result': result,
         'reason': reason, 'plies': len(moves), 'moves': moves,
         'log': log, 'seconds': round(time.time() - t0, 1)}
    atomic_dump(g, fn)
    print(f"{PREFIX} {ARM} {COLOR} #{idx} {opening}: {result} {reason} "
          f"{g['plies']}plies {g['seconds']}s", flush=True)
    return g


if __name__ == '__main__':
    n = int(os.environ.get('GAMES', '100'))
    si = int(os.environ.get('SHARD_INDEX', '0'))
    st = int(os.environ.get('SHARD_TOTAL', '1'))
    idxs = ([int(x) for x in os.environ['IDXS'].split(',') if x!='']
            if os.environ.get('IDXS') else [i for i in range(n) if i % st == si])
    with Pool(int(os.environ.get('POOL_SIZE', '3'))) as pool:
        games = pool.map(play_one, idxs)
    games.sort(key=lambda g: g['game_index'])
    suffix = f'-shard{si}of{st}' if st > 1 else ''
    atomic_dump(games, os.path.join(
        OUT_DIR, f'results-{PREFIX}-{ARM}-{COLOR}{suffix}.json'))
    ow = 'red_win' if COLOR == 'red' else 'black_win'
    w = sum(g['result'] == ow for g in games)
    d = sum(g['result'] == 'draw' for g in games)
    l = len(games) - w - d
    print(f'{PREFIX.upper()} {ARM} {COLOR} shard{si}/{st} {len(games)}局 '
          f'{w}W {d}D {l}L winrate={w / max(1, len(games)):.1%} '
          f'score={(w + d / 2) / max(1, len(games)):.1%}', flush=True)
