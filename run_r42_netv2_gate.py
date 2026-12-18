#!/usr/bin/env python3
"""r42 网络 v2 晋升门:2,400 局配对,NN=v2 折叠网络 vs CTL=v1 天梯版。
两臂除了网络一字不差(rootfix 开、增量开、书关、node_bank/rep_split 关——
银行确认赛结果出来也不混进这场,归因只认网络)。判据在清单里写死:
点估计 >=53% 且对级 bootstrap 95% CI 下界 >50%,样本赛前从 1,200 提到
2,400 局,阈值没放宽(理由见 round42/netv2/PREREG-v2.md 修订二)。
attest 比银行版多三道:nnue_v2 声明跟权重文件头对账(cengine 加载时硬查),
v2 指纹跟 v1 不同(73599/34211/62724 对 96838/46858/68364,错配当场红),
ref-vectors-v2 静态分对拍 + 镜像取整恒等。两臂增量计数器都必须非零。
运行器自 run_r42_bank_confirm.py 派生,裁决/配对/落盘口径逐字沿用。
用法: MODE=attest|play PAIRS=1200 SHARD_INDEX/SHARD_TOTAL POOL_SIZE=2
"""
import hashlib, json, os, sys, time
from multiprocessing import Pool

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import cengine as ev  # noqa: E402
from match_runner import classify  # noqa: E402

MANIFEST = json.load(open(os.path.join(
    BASE, os.environ.get('MANIFEST', 'r42_netv2_gate_manifest.json'))))
MODE = os.environ.get('MODE', 'attest')
PREFIX = MANIFEST['file_prefix']


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def attest():
    for rel, want in MANIFEST['files_sha256'].items():
        got = sha256_of(os.path.join(BASE, rel))
        if got != want:
            print(f'ATTEST FAIL: sha256 of {rel} is {got}, manifest '
                  f'says {want}. Refusing.', flush=True)
            sys.exit(4)
    report = {}
    for arm, spec in MANIFEST['arms'].items():
        eng = ev.Engine(**spec['kwargs'])
        readback = {k: getattr(eng, k, '<missing>') for k in spec['kwargs']}
        if readback != spec['kwargs']:
            print(f'ATTEST FAIL [{arm}]: readback {readback} != '
                  f'{spec["kwargs"]}. Refusing.', flush=True)
            sys.exit(4)
        fp = spec['fingerprint']; nodes = []
        inc0 = ev.nnue_inc_counters()
        for fen in fp['positions']:
            board, turn = ev.parse_fen(fen)
            kw = dict(spec['kwargs'])
            kw.update(depth=fp['depth'], time_limit=None,
                      mate_scan=False, use_book=False)
            e = ev.Engine(**kw); e.best_move(board, turn)
            nodes.append(e.last_stats['nodes'])
        if nodes != fp['nodes']:
            print(f'ATTEST FAIL [{arm}]: fingerprint {nodes} != '
                  f'{fp["nodes"]}. Refusing.', flush=True)
            sys.exit(5)
        inc1 = ev.nnue_inc_counters()
        inc_delta = {k: inc1[k]-inc0[k] for k in inc1}
        if spec['kwargs'].get('nnue_incremental'):
            if inc_delta['makes_tracked'] <= 0 or inc_delta['inc_evals'] <= 0:
                print(f'ATTEST FAIL [{arm}]: nnue_incremental=True but inc counters '
                      f'delta {inc_delta}. Incremental not wired. Refusing.', flush=True)
                sys.exit(6)
        elif any(inc_delta.values()):
            print(f'ATTEST FAIL [{arm}]: incremental off but counters moved '
                  f'{inc_delta}. Refusing.', flush=True)
            sys.exit(6)
        report[arm] = {'kwargs': spec['kwargs'], 'fingerprint_nodes': nodes,
                       'inc_counters_attest_delta': inc_delta}
        print(f'ATTESTED [{arm}] fingerprint {nodes} inc_delta={inc_delta}', flush=True)
    for arm in ('NN','CTL'):
        kw=MANIFEST['arms'][arm]['kwargs']
        if kw.get('rootfix') is not True or kw.get('rootreserve') is not False:
            print(f'ATTEST FAIL [{arm}]: rootfix/rootreserve={kw.get("rootfix")}/{kw.get("rootreserve")}, combo requires True/False. Refusing.',flush=True); sys.exit(6)
    nn, ctl = MANIFEST['arms']['NN']['kwargs'], MANIFEST['arms']['CTL']['kwargs']
    if nn.get('nnue_v2') is not True or ctl.get('nnue_v2') is not False:
        print('ATTEST FAIL: nnue_v2 NN/CTL must be True/False. Refusing.',flush=True); sys.exit(6)
    diff = {k for k in set(nn) | set(ctl) if nn.get(k) != ctl.get(k)}
    if diff != {'nnue_weights', 'nnue_v2'}:
        print(f'ATTEST FAIL: arms differ in {sorted(diff)}, only the net may differ. Refusing.',flush=True); sys.exit(6)
    # ref-vectors: C 静态分对训练线 torch 导出值,镜像取整必须恒等
    import ctypes as _ct
    lib = ev._load(); lib.cs_nnue_eval_f.restype = _ct.c_double
    eng = ev.Engine(**nn)  # 加载 v2(文件头对账在 cengine 里)
    refs = json.load(open(os.path.join(BASE, 'ref-vectors-v2.json')))['refs']
    worst = 0.0
    for r in refs:
        vals = []
        for fen, want in ((r['fen'], r['score_red']), (r['mirror_fen'], r['mirror_score_red'])):
            b, t = ev.parse_fen(fen)
            got = lib.cs_nnue_eval_f(ev._encode(b), 0 if t == 'r' else 1)
            worst = max(worst, abs(got - want)); vals.append(got)
        if round(vals[0]) != round(vals[1]) or abs(vals[0] - vals[1]) > 0.01:
            print(f"ATTEST FAIL: mirror not identical {vals} for {r['fen']}. Refusing.",flush=True); sys.exit(6)
    if worst > 0.01:
        print(f'ATTEST FAIL: ref-vectors worst diff {worst} > 0.01. Refusing.',flush=True); sys.exit(6)
    print(f'REF-VECTORS OK {len(refs)} positions + mirrors, worst diff {worst:.2e} our-points',flush=True)
    return report


ARM_REPORT = attest()
OPENINGS = json.load(open(os.path.join(BASE, MANIFEST['openings_file'])))['openings']
if MODE == 'attest':
    print(f"ATTEST-ONLY OK ({len(OPENINGS)} openings, "
          f"nodes/move={MANIFEST.get('node_budget')})")
    sys.exit(0)


def atomic_dump(obj, fn):
    tmp = fn + f'.tmp{os.getpid()}'
    with open(tmp, 'w') as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, fn)


def board_after(moves):
    board, _ = ev.parse_fen(ev.START_FEN)
    for u in moves:
        f, t = ev.uci_to_move(u); board[t] = board[f]; board[f] = None
    return board


def material(board):
    vals = {'R': 900, 'N': 450, 'C': 450, 'P': 100, 'A': 200, 'B': 200, 'K': 0}
    return sum(vals[p.upper()] * (1 if p.isupper() else -1) for p in board if p)


def play_game(pair_id, nnue_color):
    """nnue_color: 'red' 或 'black'(清单里 A 臂叫 NN,B 臂叫 CTL;
    冒烟清单两臂同为默认,叫法不变,正好验镜像)。"""
    opening = OPENINGS[pair_id]
    engines = {'r': ev.Engine(**MANIFEST['arms']['NN' if nnue_color == 'red' else 'CTL']['kwargs']),
               'b': ev.Engine(**MANIFEST['arms']['CTL' if nnue_color == 'red' else 'NN']['kwargs'])}
    moves, log, seen, no_cap = [], [], {}, 0
    result, reason = 'draw', '步数上限'
    t0 = time.time()
    while len(moves) < 240:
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
            result, reason = 'draw', '三次重复'; break
        if no_cap >= 60:
            result, reason = 'draw', '60步无吃子'; break
        tele = None
        if len(moves) < len(opening['moves']):
            uci = opening['moves'][len(moves)]
        else:
            eng = engines[turn]
            move, score = eng.best_move(board, turn, seen=set(seen),
                                        max_nodes=0)
            st = eng.last_stats
            tele = {'arm': 'NN' if (turn == 'r') == (nnue_color == 'red') else 'CTL',
                    'completed_depth': st.get('completed_depth'),
                    'seconds': st.get('seconds'), 'nodes': st.get('nodes'),
                    'book': bool(st.get('book')), 'score_stm': score,
                    'root_source': st.get('root_source'), 'root_band': st.get('root_band'),
                    'root_eligible': st.get('root_eligible'), 'root_pv': st.get('root_pv'), 'bank_after': st.get('bank_after'), 'bank_extended': st.get('bank_extended')}
            uci = ev.move_to_uci(move)
        move = ev.uci_to_move(uci)
        if move not in legal:
            result = 'black_win' if turn == 'r' else 'red_win'
            reason = f'非法着 {uci}'; break
        piece, cap = board[move[0]], board[move[1]]
        entry = {'ply': len(moves) + 1, 'side': turn, 'move': uci,
                 'piece': piece, 'capture': cap,
                 'material_red_before': material(board),
                 'in_check_before': ev.in_check(board, turn),
                 'tags': classify(board, move, turn, len(moves))}
        if tele is not None:
            entry['telemetry'] = tele
        log.append(entry)
        no_cap = 0 if cap else no_cap + 1
        moves.append(uci)
    nn_score = {'red_win': 1.0, 'draw': 0.5, 'black_win': 0.0}[result]
    if nnue_color == 'black':
        nn_score = 1.0 - nn_score
    return {'pair_id': pair_id, 'opening_id': opening['id'],
            'opening_first': opening['first'],
            'opening_moves': opening['moves'],
            'nnue_color': nnue_color, 'nn_score': nn_score,
            'manifest_id': MANIFEST['match_id'], 'arm_report': ARM_REPORT,
            'node_budget': MANIFEST.get('node_budget'), 'time_limit': MANIFEST.get('time_limit'), 'result': result,
            'reason': reason, 'plies': len(moves), 'moves': moves,
            'log': log, 'seconds': round(time.time() - t0, 1)}


def play_pair(pair_id):
    fn = os.path.join(BASE, f'{PREFIX}-pair-{pair_id}.json')
    if os.path.exists(fn):
        return json.load(open(fn))
    c0 = ev.nnue_inc_counters()
    games = [play_game(pair_id, 'red'), play_game(pair_id, 'black')]
    c1 = ev.nnue_inc_counters()
    delta = {k: c1[k]-c0[k] for k in c1}
    if delta['makes_tracked'] <= 0 or delta['inc_evals'] <= 0:
        raise RuntimeError(f'pair {pair_id}: incremental counters did not move {delta}')
    for g in games:
        g['inc_counters_pair_delta'] = delta
    atomic_dump(games, fn)
    for g in games:
        print(f"{PREFIX} pair{pair_id} NN-{g['nnue_color']} "
              f"{g['opening_first']}: {g['result']} {g['reason']} "
              f"{g['plies']}plies {g['seconds']}s", flush=True)
    return games


if __name__ == '__main__':
    n = int(os.environ.get('PAIRS', str(MANIFEST['pairs'])))
    si = int(os.environ.get('SHARD_INDEX', '0'))
    st = int(os.environ.get('SHARD_TOTAL', '1'))
    idxs = [i for i in range(n) if i % st == si]
    with Pool(int(os.environ.get('POOL_SIZE', '4'))) as pool:
        pairs = pool.map(play_pair, idxs)
    games = [g for pr in pairs for g in pr]
    w = sum(g['nn_score'] == 1.0 for g in games)
    d = sum(g['nn_score'] == 0.5 for g in games)
    print(f"{PREFIX} shard{si}/{st}: {len(games)}局 NN {w}W {d}D "
          f"{len(games)-w-d}L score={(w+d/2)/max(1,len(games)):.1%}",
          flush=True)
