#!/usr/bin/env python3
"""第三十五轮验明正身运行器（结构性修复，参谋药方落地）。

治的病（与邮件台账同源）：状态只能来自世界，不能来自意图。三十三轮
执红臂的口径事故——运行器未登记 v528、静默回退到 depth5/4.0s，还把
记录字段写错——在本运行器里从结构上不可能重演：

(a) 无静默回退：臂必须在预注册清单（manifest JSON）中登记，ARM 不在
    清单内 → 硬错误中止（exit 3），没有任何默认配置可回退。
(b) 开赛自报＋逐项比对：每臂开赛前自报有效配置——引擎模块文件
    sha256、构造 kwargs 的属性回读（depth/time_limit/tt_mode/
    mate_scan/use_book）——与清单逐项比对，任一不符拒赛（exit 4）。
(c) 行为指纹：每臂在清单的 3 个固定基准局面以固定协议（depth=5、
    time_limit=None、mate_scan=False、use_book=False、新实例）跑
    best_move，节点数须与清单存档值逐个一致，不一致拒赛（exit 5）。
    探针引擎必须用臂自己登记的 kwargs 构建、只覆写上述协议四项，
    语义开关（tmfix/qsfix/lazyeval/node_budget/tt_mode 等）一律取
    臂登记值（第四十轮修复：第 39 轮旧法只传协议字段、开关全走
    引擎当前默认，四臂共用一个默认指纹、区分不了臂，已废）。
    Zobrist 为固定种子（Random(20261215)），节点数跨进程确定。
(d) 裁决只认实测遥测：每局落盘 arm_report（模块/sha256/kwargs 回显）
    与逐手遥测（我方每手的 completed_depth/seconds/nodes/book，取自
    best_move 的 last_stats）；聚合脚本 aggregate_r35.py 从棋谱日志
    复算分布并核对，偏离清单的裁决标 INVALID，不给数字。

用法：MODE=attest|play ARM=<臂名> COLOR=red|black MANIFEST=<json>
     GAMES、SHARD_INDEX/SHARD_TOTAL、POOL_SIZE 同旧例。
play 的对手/开局/种子口径与三十四轮确认赛一致（阶段4 模拟 T=120、
OPENINGS 轮换、配对种子公式，seed_base 由清单给出）。
"""
import hashlib, importlib, json, math, os, random, sys, time
from multiprocessing import Pool

BASE = os.path.dirname(os.path.abspath(__file__))
MANIFEST_PATH = os.environ.get('MANIFEST', 'match_manifest_r35.json')
ARM = os.environ.get('ARM', '')
COLOR = os.environ.get('COLOR', 'red')
MODE = os.environ.get('MODE', 'attest')

with open(os.path.join(BASE, MANIFEST_PATH)) as f:
    MANIFEST = json.load(f)

# 第三十六轮泛化：文件前缀由清单指定（r35 清单无此字段 → 默认 dose35，
# 旧行为逐字不变）；聚合与产物命名都走前缀，不再写死轮次。
PREFIX = MANIFEST.get('file_prefix', 'dose35')

if ARM not in MANIFEST['arms']:
    print(f'HARD ERROR: arm {ARM!r} is not registered in manifest '
          f'{MANIFEST_PATH} (registered: {sorted(MANIFEST["arms"])}). '
          f'No silent fallback exists. Refusing to run.', flush=True)
    sys.exit(3)

SPEC = MANIFEST['arms'][ARM]
TEMP = float(MANIFEST['opponent']['temp'])


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def attest(spec):
    """开赛验明正身：文件哈希 + 配置回读 + 行为指纹。全过才返回 arm_report。"""
    mod_name = spec['engine_module']
    mod_file = os.path.join(BASE, mod_name + '.py')
    digest = sha256_of(mod_file)
    if digest != spec['engine_file_sha256']:
        print(f'ATTEST FAIL [{ARM}]: sha256 of {mod_name}.py is {digest}, '
              f'manifest says {spec["engine_file_sha256"]}. Refusing.',
              flush=True)
        sys.exit(4)
    ev = importlib.import_module(mod_name)
    # 第三十六轮：C 引擎臂的构建产物（.so/头文件）一并验明正身——
    # 清单可登记 extra_files_sha256，逐个比对，不符同样拒赛。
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
        # 第四十轮修复：探针用臂自己的 kwargs 构建，只覆写固定协议
        # 四项（depth/time_limit/mate_scan/use_book）；语义开关取臂
        # 登记值，与 gen_manifest 的指纹生成同法（两边必须同法，
        # 否则 attest 必然误拒/误放）。旧法只传协议字段，开关全走
        # 引擎当前默认——第 39 轮四臂因此共用 UNION 默认指纹。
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
    report = {'arm': ARM, 'engine_module': mod_name,
              'engine_file_sha256': digest, 'kwargs': spec['kwargs'],
              'fingerprint_nodes': nodes}
    if extra:
        report['extra_files_sha256'] = extra
    print(f'ATTESTED [{ARM}] {json.dumps(report, ensure_ascii=False)}',
          flush=True)
    return report


ARM_REPORT = attest(SPEC)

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


class Opp:
    def __init__(self, seed):
        self.rng = random.Random(seed)
        self.pika = s3.Pika(multipv=8)

    def bestmove(self, moves):
        best, score, pv, cand = self.pika.search(
            moves, int(MANIFEST['opponent']['depth']))
        if len(cand) <= 1:
            return best
        w = [math.exp(-max(0, cand[0][0] - cp) / TEMP) for cp, _ in cand]
        return self.rng.choices([m for _, m in cand], weights=w)[0]

    def close(self):
        self.pika.close()


def play_one(idx):
    fn = os.path.join(os.environ.get('OUT_DIR', BASE), f'{PREFIX}-{ARM}-{COLOR}-game-{idx}.json')
    if os.path.exists(fn):
        return json.load(open(fn))
    _sched = MANIFEST.get('openings_schedule')
    opening = _sched[idx] if _sched else OPENINGS[idx % len(OPENINGS)]
    sb = int(MANIFEST['seed_base'])
    if COLOR == 'red':
        seed = sb + int(TEMP) * 1000 + idx
    else:
        seed = sb + 4 * 100000 + 16000 + idx
    pika = Opp(seed)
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
                # 第三十七轮泛化：清单可给臂登记 max_nodes（固定节点
                # 预算口径），未登记者逐字旧行为（不传该参数）。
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
                        'book': bool(st.get('book')), 'black_book': bool(st.get('black_book'))}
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
         'stage': 4, 'temp': TEMP, 'manifest_id': MANIFEST['match_id'],
         'arm_report': ARM_REPORT, 'seed': seed, 'result': result,
         'reason': reason, 'plies': len(moves), 'moves': moves,
         'log': log, 'seconds': round(time.time() - t0, 1)}
    atomic_dump(g, fn)
    print(f"{PREFIX} {ARM} {COLOR} #{idx} {opening}: {result} {reason} "
          f"{g['plies']}plies {g['seconds']}s", flush=True)
    return g


if __name__ == '__main__':
    n = int(os.environ.get('GAMES', '200'))
    si = int(os.environ.get('SHARD_INDEX', '0'))
    st = int(os.environ.get('SHARD_TOTAL', '1'))
    idxs = [int(x) for x in os.environ['IDXS'].split(',')] if os.environ.get('IDXS') else [i for i in range(n) if i % st == si]
    with Pool(int(os.environ.get('POOL_SIZE', '3'))) as pool:
        games = pool.map(play_one, idxs)
    games.sort(key=lambda g: g['game_index'])
    suffix = f'-shard{si}of{st}' if st > 1 else ''
    atomic_dump(games, os.path.join(
        os.environ.get('OUT_DIR', BASE), f'results-{PREFIX}-{ARM}-{COLOR}{suffix}.json'))
    ow = 'red_win' if COLOR == 'red' else 'black_win'
    w = sum(g['result'] == ow for g in games)
    d = sum(g['result'] == 'draw' for g in games)
    l = len(games) - w - d
    print(f'{PREFIX.upper()} {ARM} {COLOR} shard{si}/{st} {len(games)}局 '
          f'{w}W {d}D {l}L winrate={w / max(1, len(games)):.1%} '
          f'score={(w + d / 2) / max(1, len(games)):.1%}', flush=True)
