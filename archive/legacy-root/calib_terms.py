#!/usr/bin/env python3
"""第三十二轮：v5.16r evaluate() 分项版（定版口径：_AB 空、_NEW 空）。
与 engine_v516r.evaluate 语义逐项一致，仅把总分拆成命名项返回 dict，
红方视角（正分红优）。对账要求：sum(terms.values()) == evaluate(board)。
项：base 子力+静态位置 / mob 马车机动 / knightbonus 马开局与底线 /
cpen 炮深无照应罚 / rcorner 车开局角项 / beary 象早动 / bblock 象堵车 /
abonus 仕有威胁加分 / aearly 仕早动 / kthreat 帅中路受威胁 /
koff 帅离位 / kadv 残局帅参战 / pin 牵制 / hang 悬子 / combo 组合进攻 /
palace_esc 帅逃逸格 / palace_mid 残局中路罚 / advamp 优势放大。
"""
import engine_v516r as ev

assert not ev._AB and not ev._NEW, '分项版只对定版口径（_AB/_NEW 均空）'

RAYS, KNIGHT_DEST, SQ_XY = ev.RAYS, ev.KNIGHT_DEST, ev.SQ_XY
_BASE, _C_PEN, _R_CORNER = ev._BASE, ev._C_PEN, ev._R_CORNER
_B_EARLY, _B_BLOCK = ev._B_EARLY, ev._B_BLOCK
_A_BONUS, _A_EARLY, _K_HOME, _K_ADV = ev._A_BONUS, ev._A_EARLY, ev._K_HOME, ev._K_ADV
_HANG_PEN = ev._HANG_PEN

TERM_NAMES = ('base', 'mob', 'knightbonus', 'cpen', 'rcorner', 'beary',
              'bblock', 'abonus', 'aearly', 'kthreat', 'koff', 'kadv',
              'pin', 'hang', 'combo', 'palace_esc', 'palace_mid', 'advamp')


def evaluate_terms(board):
    T = {k: 0 for k in TERM_NAMES}
    pieces = [(i, p) for i, p in enumerate(board) if p is not None]
    press_r = press_b = 0
    guards_r = guards_b = 0
    advisors_r = advisors_b = 0
    attackers_r = attackers_b = 0
    big_r = big_b = 0
    support_r = support_b = False
    king_r = king_b = -1
    att_r = bytearray(90)
    att_b = bytearray(90)
    for i, p in pieces:
        x, y = SQ_XY[i]
        if p in 'RNBAKCP':
            att = att_r
            if p == 'K':
                king_r = i
            elif p in 'AB':
                guards_r += 1
                if p == 'A':
                    advisors_r += 1
            if p in 'RNCP' and 2 <= x <= 6 and y <= 3:
                press_b += 1
            if p in 'RNC':
                big_r += 1
                if y <= 4:
                    attackers_r += 1
                    if p in 'RN':
                        support_r = True
        else:
            att = att_b
            if p == 'k':
                king_b = i
            elif p in 'ab':
                guards_b += 1
                if p == 'a':
                    advisors_b += 1
            if p in 'rncp' and 2 <= x <= 6 and y >= 6:
                press_r += 1
            if p in 'rnc':
                big_b += 1
                if y >= 5:
                    attackers_b += 1
                    if p in 'rn':
                        support_b = True
        if p in 'RKrk':
            for ray in RAYS[i]:
                for to in ray:
                    att[to] = 1
                    if board[to] is not None:
                        break
        elif p in 'Cc':
            for ray in RAYS[i]:
                screen = False
                for to in ray:
                    if board[to] is not None:
                        if screen:
                            att[to] = 1
                            break
                        screen = True
        elif p in 'Nn':
            for to, leg in KNIGHT_DEST[i]:
                if board[leg] is None:
                    att[to] = 1
        elif p in 'Pp':
            for to in (ev.PAWN_DEST_R[i] if p == 'P' else ev.PAWN_DEST_B[i]):
                att[to] = 1
    threat_r, threat_b = press_r, press_b
    if king_r >= 0 and SQ_XY[king_r][0] == 4:
        sq, screens = king_r - 9, 0
        while sq >= 0:
            q = board[sq]
            if q is not None:
                if screens == 0:
                    if q == 'r':
                        threat_r += 1
                    screens = 1
                else:
                    if q == 'c':
                        threat_r += 1
                    break
            sq -= 9
    if king_b >= 0 and SQ_XY[king_b][0] == 4:
        sq, screens = king_b + 9, 0
        while sq < 90:
            q = board[sq]
            if q is not None:
                if screens == 0:
                    if q == 'R':
                        threat_b += 1
                    screens = 1
                else:
                    if q == 'C':
                        threat_b += 1
                    break
            sq += 9
    total_big = big_r + big_b
    opening = total_big >= 10
    for i, p in pieces:
        red = p in 'RNBAKCP'
        sgn = 1 if red else -1
        T['base'] += sgn * _BASE[p][i]
        threat, support = (threat_r, support_r) if red else (threat_b, support_b)
        t = p.upper()
        if t == 'N':
            x, y = SQ_XY[i]
            mob = 0
            for to, leg in KNIGHT_DEST[i]:
                if board[leg] is None:
                    q = board[to]
                    if q is None or (q in 'rnbakcp' if red else q in 'RNBAKCP'):
                        mob += 1
            T['mob'] += sgn * mob * 9
            if (y == 9 if red else y == 0):
                T['knightbonus'] += sgn * (-80 if opening else -35)
            elif opening:
                T['knightbonus'] += sgn * 70
        elif t == 'C':
            pen = _C_PEN[p][i]
            if pen and not support:
                T['cpen'] -= sgn * pen
        elif t == 'R':
            mob = 0
            for ray in RAYS[i]:
                for to in ray:
                    mob += 1
                    if board[to] is not None:
                        break
            T['mob'] += sgn * mob * 5
            if opening:
                T['rcorner'] += sgn * (-30 if _R_CORNER[p][i] else 30)
        elif t == 'B':
            if total_big >= 8 and threat == 0 and _B_EARLY[p][i]:
                T['beary'] -= sgn * 60
            corner = _B_BLOCK[p][i]
            if corner >= 0 and board[corner] == ('R' if red else 'r'):
                T['bblock'] -= sgn * 65
        elif t == 'A':
            if threat >= 1:
                T['abonus'] += sgn * _A_BONUS[p][i]
            elif total_big >= 8 and _A_EARLY[p][i]:
                T['aearly'] -= sgn * 80
        elif t == 'K':
            if SQ_XY[i][0] == 4 and threat >= 1:
                T['kthreat'] -= sgn * (100 if threat == 1 else 200)
            if total_big >= 7 and not _K_HOME[p][i]:
                T['koff'] -= sgn * 280
            elif total_big <= 4 and threat == 0:
                T['kadv'] += sgn * _K_ADV[p][i]
    for kp, sign, own_big, opp_rc in ((king_r, 1, 'RNC', 'rc'),
                                      (king_b, -1, 'rnc', 'RC')):
        if kp < 0:
            continue
        for ray in RAYS[kp]:
            first = None
            for to in ray:
                q = board[to]
                if q is not None:
                    if first is None:
                        first = q
                    else:
                        if q in opp_rc and first in own_big:
                            T['pin'] -= sign * (90 if q in 'Rr' else 60)
                        break
    for i, p in pieces:
        if p in 'RNC':
            if att_b[i] and not att_r[i]:
                T['hang'] -= _HANG_PEN[p]
        elif p in 'rnc':
            if att_r[i] and not att_b[i]:
                T['hang'] += _HANG_PEN[p]
    if attackers_r >= 2:
        T['combo'] += (attackers_r - 1) * 70
    if attackers_b >= 2:
        T['combo'] -= (attackers_b - 1) * 70
    for g, adv_cnt, pr, kp, sign, king_dest, threat in (
            (guards_r, advisors_r, press_r, king_r, 1, ev.KING_DEST_R, threat_r),
            (guards_b, advisors_b, press_b, king_b, -1, ev.KING_DEST_B, threat_b)):
        if kp >= 0:
            if SQ_XY[kp][0] == 4 and total_big <= 6 and threat >= 1:
                T['palace_mid'] -= sign * 170
            escapes = 0
            for to in king_dest[kp]:
                if board[to] is None:
                    escapes += 1
            T['palace_esc'] += sign * escapes * 20
    score = sum(T.values())
    if score > 300:
        T['advamp'] += attackers_r * 15
    elif score < -300:
        T['advamp'] -= attackers_b * 15
    return T
