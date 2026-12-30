#!/usr/bin/env python3
"""r45 补测:nextsp-s7 执红——与 r44 只执黑专项逐项同口径、只换边。
最终网 nextsp-s7(清单 NEW 臂 kwargs 逐字)执红先行,对皮卡鱼 UCI_Elo 2000
钉节点 120000 执黑,400 局。开局=openings-h2h.json 前 400 个 12 半步平衡
前缀(与黑专项/皮卡鱼自对弈基线/A 方案配对考试同一批)。目的:补齐
nextsp 在同一把尺上的红得分率,算同尺红黑差(红得分率-黑 54.00%)。
为什么钉节点不按秒:同黑专项——限强在固定层挑着,按时钟走强度跟池子
机器绑死(2026-12-20 实查),对手只认 go nodes。
裁判照黑专项:adjudication.py 长将/长捉判负、子力不足判和、240 半步
上限、时间保险丝只标 truncated 不判和。产物逐局 json,格式同黑专项。
判据见清单 criterion,脚本里不判。
环境:MODE=attest|play MANIFEST=match_manifest_redfill.json
POOL=buildpulse IDXS=0,1,... POOL_SIZE=4 OUT_DIR=out-<池>-s<片号>
"""
import hashlib, importlib, json, os, re, subprocess, sys, time
from multiprocessing import Pool

BASE = os.path.dirname(os.path.abspath(__file__))
MANIFEST_PATH = os.environ.get('MANIFEST', 'match_manifest_redfill.json')
ARM = 'REDFILL'
COLOR = os.environ.get('COLOR', 'red')
assert COLOR == 'red', '只执红补测:COLOR 只能是 red'
MODE = os.environ.get('MODE', 'attest')

with open(os.path.join(BASE, MANIFEST_PATH)) as f:
    MANIFEST = json.load(f)

PREFIX = MANIFEST.get('file_prefix', 'blackspec') + '-' + os.environ.get('POOL', '?')
OUT_DIR = os.path.join(BASE, os.environ.get('OUT_DIR', '.'))
os.makedirs(OUT_DIR, exist_ok=True)
SPEC = MANIFEST['arms'][ARM]
OPP = MANIFEST['opponent']
assert OPP['type'] == 'pikafish_uci_elo'
OPENINGS = json.load(open(os.path.join(BASE, MANIFEST['openings']['file'])))['openings']


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def attest(spec):
    """我方验明正身:文件哈希 + 配置回读 + 行为指纹(同钉节点天梯)。"""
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
                            mate_scan=False, use_book=False, black_book=False, black_book_path=None,
                            red_book=False)
        e = ev.Engine(**probe_kwargs)
        e.best_move(board, turn)
        nodes.append(e.last_stats['nodes'])
    if nodes != fp['nodes']:
        print(f'ATTEST FAIL [{ARM}]: fingerprint nodes {nodes} != '
              f'manifest {fp["nodes"]}. Refusing.', flush=True)
        sys.exit(5)
    if spec['kwargs'].get('nnue_incremental'):
        c = ev.nnue_inc_counters()
        print(f'NNUE INC COUNTERS {c}', flush=True)
        if not c or sum(c.values() if isinstance(c, dict) else c) <= 0:
            print('ATTEST FAIL: incremental counters zero', flush=True)
            sys.exit(5)
    report = {'arm': ARM, 'engine_module': mod_name,
              'engine_file_sha256': digest, 'kwargs': spec['kwargs'],
              'fingerprint_nodes': nodes}
    if extra:
        report['extra_files_sha256'] = extra
    print(f'ATTESTED [{ARM}] {json.dumps(report, ensure_ascii=False)}',
          flush=True)
    return report


def attest_opponent():
    """对手验明正身:二进制/NNUE 哈希 + uci 选项回显含限强两项。"""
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


ARM_REPORT = attest(SPEC)
OPP_REPORT = attest_opponent()

if MODE == 'attest':
    print(f'ATTEST-ONLY OK [{ARM}]')
    sys.exit(0)

# ---------------- play mode ----------------
ev = importlib.import_module(SPEC['engine_module'])
from match_runner import classify  # noqa: E402
import run_stage3_v514 as s3  # noqa: E402
import adjudication as adj  # noqa: E402


def atomic_dump(obj, fn):
    tmp = fn + f'.tmp{os.getpid()}'
    with open(tmp, 'w') as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, fn)


class OppElo:
    """皮卡鱼 Elo 档对手:常驻进程,限强选着全由其内部机制决定。"""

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
        # 钉节点:限强在固定层挑着,尾巴搜索按时钟跑会把深浅不一的
        # 置换表喂给下一手,强度就跟机器绑上了(2026-12-20 实查)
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
    fn = os.path.join(OUT_DIR, f'{PREFIX}-{ARM}-red-game-{idx}.json')
    if os.path.exists(fn):
        return json.load(open(fn))
    opening = OPENINGS[idx]
    sb = int(MANIFEST['seed_base'])
    seed = sb + 400000 + idx
    pika = OppElo()
    pika.new_game()
    moves, log, no_cap = [], [], 0
    positions = [ev.to_fen(s3.board_after([]), 'r')]
    check_counts = {'r': 0, 'b': 0}
    adjudication_info = None
    result, reason = 'draw', '步数上限'  # 240 半步,裁定之后判
    ours = ev.Engine(**SPEC['kwargs'])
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
                 'tags': classify(board, move, turn, len(moves))
                 if arm == 'ours' else []}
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
                # 时间保险丝只防一片挂死整场。截断局明标 truncated,
                # 聚合不许算和、必须点名重跑或剔除报数。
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
            ours_turn = turn == 'r'
            if ours_turn:
                move, _score = ours.best_move(
                    board, turn, seen=set(positions),
                    history=(list(positions), list(moves)),
                    max_nodes=int(SPEC['max_nodes']))
                st = ours.last_stats
                tele = {'completed_depth': st.get('completed_depth'),
                        'seconds': st.get('seconds'),
                        'nodes': st.get('nodes'),
                        'score': _score,
                        'bank_after': st.get('bank_after'),
                        'bank_base_cap': st.get('bank_base_cap'),
                        'bank_extended': st.get('bank_extended'),
                        'bank_ext_cap': st.get('bank_ext_cap'),
                        'bank_cum_ratio': st.get('bank_cum_ratio'),
                        'black_book': bool(st.get('black_book')),
                        'red_book': bool(st.get('red_book')),
                        'book': bool(st.get('book')),
                        'banned': st.get('banned') or {}}
                apply(ev.move_to_uci(move), tele, 'ours')
            else:
                uci = pika.bestmove(moves)
                apply(uci, {'pika': pika.last}, 'pika')
    finally:
        pika.close()
    g = {'game_index': idx, 'opening_index': idx, 'opening': opening,
         'our_color': 'red',
         'opponent': OPP_REPORT, 'manifest_id': MANIFEST['match_id'],
         'arm_report': ARM_REPORT, 'seed': seed, 'result': result,
         'reason': reason, 'plies': len(moves), 'moves': moves,
         'adjudication': adjudication_info,
         'pool': os.environ.get('POOL', '?'),
         'shard': int(os.environ.get('SHARD_INDEX', '-1')),
         'log': log, 'seconds': round(time.time() - t0, 1)}
    atomic_dump(g, fn)
    print(f"{PREFIX} {ARM} red #{idx}: {result} {reason} "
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
        OUT_DIR, f'results-{PREFIX}-{ARM}-red{suffix}.json'))
    w = sum(g['result'] == 'red_win' for g in games)
    d = sum(g['result'] == 'draw' for g in games)
    l = len(games) - w - d
    print(f'{PREFIX.upper()} {ARM} red shard{si}/{st} {len(games)}局 '
          f'{w}W {d}D {l}L score={(w + d / 2) / max(1, len(games)):.1%}',
          flush=True)
