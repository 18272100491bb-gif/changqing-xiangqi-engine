#!/usr/bin/env python3
"""小网络固定时间快筛:网络版 vs 现行默认,同开局配对头对头。参谋补充的加测,不是改判据:固定节点会美化慢评估(网络每节点贵约1.85-2倍),晋升门建议以固定时间为准。双方同 3.85 秒/手(默认版在固定节点 3,024,896 版 CircleCI 实测 3.85 秒/手),引擎自带时间管理(tmfix 主预算82%+根复核填满)。配对两臂同机同进程先后跑同一局,机器速度漂移对两臂同向;遥测记实测节点/秒数/NPS。

一对 = 同一条开局打两局,网络执红一局、执黑一局,双方同固定
节点预算。裁决口径逐字沿用 run_match_r35(240 手上限、无合法着
按绝杀/困毙判负、三次重复和、60 步无吃子和、非法着判负);
开局 8 手也走同一个循环回放,重复计数和无吃子计数跟正常对局
一模一样,不开小灶。

验明正身照 r35 的规矩:清单登记两臂 kwargs、文件哈希(含权重
文件和开局书)、行为指纹,开赛前逐项比对,不符拒赛。默认臂
指纹必须是 [85393, 37806, 108504],这条同时证明开关关着的
引擎没被这次改动碰过。

用法: MODE=attest|play MANIFEST=nnue_screen_manifest.json
      PAIRS=200 SHARD_INDEX/SHARD_TOTAL POOL_SIZE=4
分片按对切,同一对的两局永远在同一分片同一进程里打完。
"""
import hashlib, json, os, sys, time
from multiprocessing import Pool

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import cengine as ev  # noqa: E402
from match_runner import classify  # noqa: E402

MANIFEST = json.load(open(os.path.join(
    BASE, os.environ.get('MANIFEST', 'nnue_screen_manifest.json'))))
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
        report[arm] = {'kwargs': spec['kwargs'], 'fingerprint_nodes': nodes}
        print(f'ATTESTED [{arm}] fingerprint {nodes}', flush=True)
    if MANIFEST['arms']['CTL']['fingerprint']['nodes'] != [85393, 37806, 108504]:
        print('ATTEST FAIL: CTL fingerprint in manifest is not the '
              'current default. Refusing.', flush=True)
        sys.exit(5)
    return report


ARM_REPORT = attest()
OPENINGS = json.load(open(os.path.join(BASE, MANIFEST['openings_file'])))['openings']
if MODE == 'attest':
    print(f"ATTEST-ONLY OK ({len(OPENINGS)} openings, "
          f"sec/move={MANIFEST['time_limit']})")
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
                    'book': bool(st.get('book')), 'score_stm': score}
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
            'node_budget': 0, 'time_limit': MANIFEST['time_limit'], 'result': result,
            'reason': reason, 'plies': len(moves), 'moves': moves,
            'log': log, 'seconds': round(time.time() - t0, 1)}


def play_pair(pair_id):
    fn = os.path.join(BASE, f'{PREFIX}-pair-{pair_id}.json')
    if os.path.exists(fn):
        return json.load(open(fn))
    games = [play_game(pair_id, 'red'), play_game(pair_id, 'black')]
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
