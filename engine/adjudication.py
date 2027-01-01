#!/usr/bin/env python3
"""重复局面裁定（运行器和引擎共用一份逻辑，防口径漂移）。

口径依据《中国象棋竞赛规则》2020 版（原文存 round44/adjudication/rules-2020.pdf）：
23.5.1 单方长将立即判负；24.9 长将=连续不停将军形成循环、首着吃子
不计（循环内无吃子，天然满足）；24.13/25.3 禁止着法对允许着法犯禁方
变着；26.1 帅兵本身允许长捉；26.9 双方禁止着法除长杀/长捉车/长捉
无根子等外不变作和；4.2.4/22.2 自然限着 60 回合、将军着最多计 10 着。单方面长将不许可、长将立即判负；
长将/长杀/长捉/一将一捉等是禁止着法，闲着是允许着法；一方禁止、
另一方允许时犯禁方必须变着，不变判负；双方同类不变作和。自然限着
是连续 60 个回合（双方各 60 着 = 120 半步）无吃子，不是 60 半步。

机器实现跟正式裁判有三处明确差距，写死在这儿不装全：
1. 触发点：同一局面（带行棋方）第三次出现即裁，循环取第二次到第
   三次之间那段。2020 版 23.1 说「循环反复达三次」、23.5.2 其他待判
   局面还允许两回合内变着，23.4 三个以上点交替九回合也可裁、4.3 前
   25 回合不变作和由红方变着——这些裁判程序机器对局没照搬。咱们的
   触发比正式裁判早一圈、判负不给变着宽限，好处是引擎禁着和运行器
   同口径、跟旧天梯触发时机可比；皮卡鱼亚洲规则第二次重复就裁，更早。
2. 「杀」（下一着连续照将将死的杀着）没实现。一将一杀在这份实现里
   会被看成将+闲（除非那手同时构成捉），判和，正式规则是禁止着法。
3. 「捉」只认保守子集：这着新造成对无根子力的直接吃子威胁（将帅/
   兵卒单独捉按闲，未过河兵不算子力）。正式定义还含连续照将吃子、
   完整交换得子、假根少根、捉后被将死等，咱们没全做。所以长捉是
   「认出来的都判、没认出来的漏判和」，不反过来冤枉正常棋。

历史格式：positions = [初始FEN, 每手后FEN...]，moves = UCI 列表，
len(positions) = len(moves)+1。FEN 带行棋方。
"""
import engine_v516r as _py

NATURAL_LIMIT_PLIES = 120          # 60 回合（4.2.4）
CHECK_CAP = 10                     # 22.2 将军着最多计 10 着


def natural_limit_step(counter, check_counts, color, capture, gives_check):
    """自然限着计数一手。吃子清零；某方将军着超过 10 着后，那些将军着
    不再推进计数（皮卡鱼 check10 同法；正式规则是提和方口径，自动裁定
    对双方都封顶，这点在报告里明说）。返回 (counter, check_counts)。"""
    if capture:
        return 0, {'r': 0, 'b': 0}
    if gives_check:
        check_counts = dict(check_counts)
        check_counts[color] = check_counts.get(color, 0) + 1
        if check_counts[color] > CHECK_CAP:
            return counter, check_counts
    return counter + 1, check_counts
# 最终口径(拐子 2026-12-19 20:13):240 半步上限保留(运行器里),
# 自然限着整条不要——下面 natural_limit_step 留着备查,运行器没接。
_VALUABLE = set('RNCAB')


def _other(c):
    return 'b' if c == 'r' else 'r'


def _attackers(board, sq, by):
    """by 方能吃到 sq 的棋子（把 sq 临时换成对方兵，让吃子生成认它）。"""
    old = board[sq]
    board[sq] = 'p' if by == 'r' else 'P'
    try:
        return [(frm, board[frm]) for frm, to in
                _py.pseudo_moves(board, by, captures_only=True) if to == sq]
    finally:
        board[sq] = old


def _undefended_threats(board, by):
    """by 方正威胁着的对方无根子力集合 {格: 攻击者子种集合}。"""
    opp = _other(by)
    out = {}
    for sq, p in enumerate(board):
        if p is None or _py.color_of(p) != opp:
            continue
        t = p.upper()
        if t == 'P':
            y = sq // 9
            crossed = y <= 4 if opp == 'r' else y >= 5
            if not crossed:
                continue
        elif t not in _VALUABLE:
            continue
        atk = _attackers(board, sq, by)
        atk = [a for a in atk if a[1].upper() not in 'KP']
        if atk and not _attackers(board, sq, opp):
            out[sq] = {a[1].upper() for a in atk}
    return out


def move_kind(board_before, move, color):
    """一着的性质：'将' / '捉' / '闲'（从重定性，将压过捉）。"""
    board = list(board_before)
    frm, to = move
    captured = board[to]
    before = _undefended_threats(board, color)
    board[to] = board[frm]
    board[frm] = None
    if _py.in_check(board, _other(color)):
        return '将'
    after = _undefended_threats(board, color)
    # 捉必须产生于刚走的这着：新格，或原来没被威胁。被吃掉的子不算。
    new = {sq for sq in after if sq not in before}
    return '捉' if new else '闲'


def repetition_verdict(positions, moves):
    """最后局面若第三次出现，返回裁定 dict；否则 None。

    verdict: 'red_loss'/'black_loss'/'draw'；reason 人话；kinds 是循环里
    逐手性质（跟 moves[cycle[0]:cycle[1]] 对齐）。
    """
    last = positions[-1]
    occ = [i for i, f in enumerate(positions) if f == last]
    if len(occ) < 3:
        return None
    a, b = occ[-2], occ[-1]
    board, turn = _py.parse_fen(positions[a])
    kinds, sides = [], []
    for p in range(a, b):
        mv = _py.uci_to_move(moves[p])
        kinds.append(move_kind(board, mv, turn))
        sides.append(turn)
        board[mv[1]] = board[mv[0]]
        board[mv[0]] = None
        turn = _other(turn)
    per = {c: [k for k, s in zip(kinds, sides) if s == c] for c in 'rb'}
    def all_check(c):
        return bool(per[c]) and all(k == '将' for k in per[c])
    def all_attack(c):
        return bool(per[c]) and all(k in ('将', '捉') for k in per[c])
    loser = reason = None
    for c in 'rb':
        if all_check(c) and not all_check(_other(c)):
            loser, reason = c, '长将判负'
    if loser is None:
        for c in 'rb':
            if all_attack(c) and not all_attack(_other(c)):
                loser = c
                reason = ('长捉判负' if all(k == '捉' for k in per[c])
                          else '将捉交替判负')
    if loser:
        verdict = 'red_loss' if loser == 'r' else 'black_loss'
    else:
        verdict, reason = 'draw', '三次重复'
    return {'verdict': verdict, 'reason': reason, 'cycle': [a, b],
            'kinds': kinds, 'sides': sides,
            'per_side': {c: ''.join(per[c]) for c in 'rb'}}


def insufficient_material(board):
    """双方都只剩将仕象：谁也将不死谁。正式规则「双方均无可能取胜的
    简单局势」的保守子集，有兵/车马炮任何一样都不在这儿判。"""
    return not any(p and p.upper() in 'RNCP' for p in board)


def losing_moves(board, color, positions, moves):
    """根层禁着：走了会让我方被裁定判负的着法集合（(frm,to) 元组）。

    两层都算，因为裁定不看是谁走完最后一步：
    1. 这着直接让局面第三次出现，且循环判我方负；
    2. 这着之后对方存在一手应着，能让局面第三次出现并判我方负
       （长将里最常见：我将军、对方应将把局面送回第三次。对方
       知道规则就会选这手，所以这着实际已经输了）。
    只在局面次数够得着第三次时才做裁定检查，正常棋零开销近似。
    """
    from collections import Counter
    counts = Counter(positions)
    opp = _other(color)
    my_loss = 'red_loss' if color == 'r' else 'black_loss'
    banned = {}
    for mv in _py.legal_moves(list(board), color):
        b = list(board)
        b[mv[1]] = b[mv[0]]; b[mv[0]] = None
        fen = _py.to_fen(b, opp)
        uci = _py.move_to_uci(mv)
        if counts[fen] >= 2:
            v = repetition_verdict(positions + [fen], moves + [uci])
            if v and v['verdict'] == my_loss:
                banned[mv] = v['reason']
                continue
        # 对方一手补全：只查能落到「已出现两次」局面的应着
        for rm in _py.legal_moves(list(b), opp):
            b2 = list(b)
            b2[rm[1]] = b2[rm[0]]; b2[rm[0]] = None
            fen2 = _py.to_fen(b2, color)
            if counts[fen2] + (fen2 == fen) >= 2:
                v = repetition_verdict(positions + [fen, fen2],
                                       moves + [uci, _py.move_to_uci(rm)])
                if v and v['verdict'] == my_loss:
                    banned[mv] = v['reason'] + '（对方应着补全）'
                    break
    return banned
