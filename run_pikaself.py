#!/usr/bin/env python3
"""r45 皮卡鱼自对弈红黑差基线:双边同用黑专项的皮卡鱼对手配置
(Pikafish-2023-03-05、UCI_LimitStrength、UCI_Elo 2000、Threads 1、
Hash 128、go nodes 120000),开局=openings-h2h.json 前 400 个 12 半步
平衡前缀(与 r44-blackspec-400 / r45-optiona-blackspec 同一批),
每开局只打 1 局:双边同引擎同设置是确定性的,换边重打只会打出同一局。
目的:量皮卡鱼自己在同口径下的红黑得分率差,给 nextsp-s7 只执黑
54.00%(同批 400 开局)当对照基线。
裁判逐字照黑专项:adjudication.py 长将/长捉判负、子力不足判和、
240 半步上限、时间保险丝只标 truncated 不判和(truncated 不许算进
得分率,点名补跑)。棋盘/规则库用 cengine/run_stage3_v514/match_runner
(与黑专项同哈希,只作规则库、不作棋手);着法全部来自两个皮卡鱼进程
(红、黑各一个常驻进程,各自 Hash 跨局内保持,与黑专项里皮卡鱼执红
时的进程形态一致)。
环境:MODE=attest|play MANIFEST=match_manifest_pikaself.json
POOL=buildpulse|avrea|runloft IDXS=0,1,... POOL_SIZE=4 OUT_DIR=out-<池>-s<片>
"""
import hashlib, json, os, re, subprocess, sys, time
from multiprocessing import Pool

BASE = os.path.dirname(os.path.abspath(__file__))
MANIFEST_PATH = os.environ.get('MANIFEST', 'match_manifest_pikaself.json')
ARM = 'PIKASELF'
MODE = os.environ.get('MODE', 'attest')

with open(os.path.join(BASE, MANIFEST_PATH)) as f:
    MANIFEST = json.load(f)

PREFIX = MANIFEST.get('file_prefix', 'pikaself') + '-' + os.environ.get('POOL', '?')
OUT_DIR = os.path.join(BASE, os.environ.get('OUT_DIR', '.'))
os.makedirs(OUT_DIR, exist_ok=True)
OPP = MANIFEST['opponent']
assert OPP['type'] == 'pikafish_uci_elo'
OPENINGS = json.load(open(os.path.join(BASE, MANIFEST['openings']['file'])))['openings']


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def attest_caliber():
    """口径验明:规则库/开局/裁判文件哈希逐项对清单,差一个就拒跑。"""
    for rel, want in MANIFEST['caliber_sha256'].items():
        got = sha256_of(os.path.join(BASE, rel))
        if got != want:
            print(f'ATTEST FAIL [caliber]: sha256 of {rel} is {got}, '
                  f'manifest says {want}. Refusing.', flush=True)
            sys.exit(4)
    print(f"ATTESTED [caliber] {json.dumps(MANIFEST['caliber_sha256'])}",
          flush=True)


def attest_opponent():
    """皮卡鱼验明正身:二进制/NNUE 哈希 + uci 选项回显含限强两项。
    (与 run_blackspec.py 的 attest_opponent 逐字同口径,双边共用这一份配置。)"""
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
              'go_nodes': OPP.get('go_nodes'),
              'uci_options_seen': names}
    print(f'OPP ATTESTED {json.dumps(report, ensure_ascii=False)}',
          flush=True)
    return report


attest_caliber()
OPP_REPORT = attest_opponent()

if MODE == 'attest':
    print(f'ATTEST-ONLY OK [{ARM}]')
    sys.exit(0)

# ---------------- play mode ----------------
import cengine as ev  # noqa: E402  只作棋盘/规则库,不作棋手
from match_runner import classify  # noqa: E402  与黑专项同哈希
import run_stage3_v514 as s3  # noqa: E402
import adjudication as adj  # noqa: E402


def atomic_dump(obj, fn):
    tmp = fn + f'.tmp{os.getpid()}'
    with open(tmp, 'w') as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, fn)


class OppElo:
    """皮卡鱼 Elo 档:常驻进程,限强选着全由其内部机制决定。
    (与 run_blackspec.py 的 OppElo 逐字同口径。)"""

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
            if 'No such option' in line:
                raise RuntimeError(f'皮卡鱼不认选项,整片判死: {line.strip()}')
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
        assert 'go_nodes' in OPP and 'movetime_ms' not in OPP, '对手必须钉节点'
        self.send(f"go nodes {int(OPP['go_nodes'])}")
        infos = []
        while True:
            line = self.p.stdout.readline()
            if not line:
                raise RuntimeError('pikafish exited')
            if 'No such option' in line:
                raise RuntimeError(line.strip())
            if line.startswith('info depth'):
                d = dict(re.findall(r'\b(depth|nodes|time) (\d+)', line))
                infos.append({k: int(v) for k, v in d.items()})
            if 'bestmove' in line:
                break
        self.last = {'max_depth': max((i['depth'] for i in infos), default=0),
                     'nodes': max((i['nodes'] for i in infos), default=0),
                     'time_ms': max((i.get('time', 0) for i in infos), default=0)}
        return line.split()[1]

    def close(self):
        try:
            self.send('quit')
            self.p.wait(timeout=5)
        except Exception:
            self.p.kill()


def play_one(idx):
    fn = os.path.join(OUT_DIR, f'{PREFIX}-{ARM}-game-{idx}.json')
    if os.path.exists(fn):
        return json.load(open(fn))
    opening = OPENINGS[idx]
    sb = int(MANIFEST['seed_base'])
    seed = sb + 400000 + idx
    red = OppElo()
    black = OppElo()
    red.new_game()
    black.new_game()
    moves, log, no_cap = [], [], 0
    positions = [ev.to_fen(s3.board_after([]), 'r')]
    check_counts = {'r': 0, 'b': 0}
    adjudication_info = None
    result, reason = 'draw', '步数上限'  # 240 半步,裁定之后判
    t0 = time.time()

    def apply(uci, tele, arm):
        nonlocal no_cap, check_counts
        turn = 'r' if len(moves) % 2 == 0 else 'b'
        board = s3.board_after(moves)
        move = ev.uci_to_move(uci)
        assert move in ev.legal_moves(board, turn), \
            f'非法着 {uci} op{idx} ply{len(moves) + 1} arm{arm}'
        piece, cap = board[move[0]], board[move[1]]
        entry = {'ply': len(moves) + 1, 'side': turn, 'move': uci,
                 'arm': arm, 'piece': piece, 'capture': cap,
                 'our_eval_red_before': ev.evaluate(board),
                 'material_red_before': s3.material(board),
                 'in_check_before': ev.in_check(board, turn),
                 'tags': []}
        if tele is not None:
            entry['telemetry'] = tele
        log.append(entry)
        moves.append(uci)
        nb = s3.board_after(moves)
        opp = 'b' if turn == 'r' else 'r'
        no_cap, check_counts = adj.natural_limit_step(
            no_cap, check_counts, turn, bool(cap), ev.in_check(nb, opp))
        positions.append(ev.to_fen(nb, opp))

    try:
        for u in opening['moves']:
            apply(u, None, 'prefix')
        _fuse = float(os.environ.get('GAME_TIME_LIMIT_SEC', '7200'))
        while True:
            if time.time() - t0 > _fuse:
                result, reason = 'truncated', '时间保险丝截断'
                break
            turn = 'r' if len(moves) % 2 == 0 else 'b'
            board = s3.board_after(moves)
            legal = ev.legal_moves(board, turn)
            if not legal:
                result = 'black_win' if turn == 'r' else 'red_win'
                reason = '绝杀' if ev.in_check(board, turn) else '困毙'
                break
            v = adj.repetition_verdict(positions, moves) if moves else None
            if v:
                adjudication_info = v
                result = ('draw' if v['verdict'] == 'draw' else
                          'black_win' if v['verdict'] == 'red_loss' else 'red_win')
                reason = v['reason']
                break
            if adj.insufficient_material(board):
                result, reason = 'draw', '子力不足'
                break
            if len(moves) >= 240:
                break  # 步数上限在裁定之后判,第240手长将也算负
            if turn == 'r':
                uci = red.bestmove(moves)
                apply(uci, {'pika': red.last}, 'pika')
            else:
                uci = black.bestmove(moves)
                apply(uci, {'pika': black.last}, 'pika')
    finally:
        red.close()
        black.close()
    g = {'game_index': idx, 'opening_index': idx, 'opening': opening,
         'sides': {'red': 'pikafish', 'black': 'pikafish'},
         'opponent': OPP_REPORT, 'manifest_id': MANIFEST['match_id'],
         'seed': seed, 'result': result,
         'reason': reason, 'plies': len(moves), 'moves': moves,
         'adjudication': adjudication_info,
         'pool': os.environ.get('POOL', '?'),
         'shard': int(os.environ.get('SHARD_INDEX', '-1')),
         'log': log, 'seconds': round(time.time() - t0, 1)}
    atomic_dump(g, fn)
    print(f"{PREFIX} {ARM} game #{idx}: {result} {reason} "
          f"{g['plies']}plies {g['seconds']}s", flush=True)
    return g


if __name__ == '__main__':
    n = int(os.environ.get('GAMES', '400'))
    si = int(os.environ.get('SHARD_INDEX', '0'))
    st = int(os.environ.get('SHARD_TOTAL', '1'))
    idxs = ([int(x) for x in os.environ['IDXS'].split(',') if x != '']
            if os.environ.get('IDXS') else [i for i in range(n) if i % st == si])
    with Pool(int(os.environ.get('POOL_SIZE', '1'))) as pool:
        games = pool.map(play_one, idxs)
    games.sort(key=lambda g: g['game_index'])
    suffix = f'-shard{si}of{st}' if st > 1 else ''
    atomic_dump(games, os.path.join(
        OUT_DIR, f'results-{PREFIX}-{ARM}{suffix}.json'))
    rw = sum(g['result'] == 'red_win' for g in games)
    d = sum(g['result'] == 'draw' for g in games)
    bw = sum(g['result'] == 'black_win' for g in games)
    tr = len(games) - rw - d - bw
    print(f'{PREFIX.upper()} {ARM} shard{si}/{st} {len(games)}局 '
          f'红{rw}W {d}D 黑{bw}W truncated{tr} '
          f'red_score={(rw + d / 2) / max(1, len(games)):.2%} '
          f'black_score={(bw + d / 2) / max(1, len(games)):.2%}',
          flush=True)
