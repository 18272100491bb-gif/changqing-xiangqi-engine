#!/usr/bin/env python3
"""复刻棋王档思路的 Python 象棋引擎：alpha-beta + 评估。
评估项：子力、位置、九宫安全、马活跃度、贪吃惩罚、组合进攻、
帅不进中宫、象不堵车路、优势压迫。
坐标：x=0..8（左到右），y=0..9（上黑方底线到下红方底线）。
红大写、黑小写：R车 N马 B象/相 A士/仕 K将/帅 C炮 P卒/兵。
UCI 坐标：file a-i 对应 x0-8，rank 0-9 对应 y9-y0（红方视角底线为0）。
"""
import sys, time

START_FEN = "rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C5C1/9/RNBAKABNR w"
# v5.2 子力重标：车≈双马/马炮，兵过河渐涨（原车600/兵60 换子判断失真）
VAL = {'R': 900, 'N': 450, 'C': 450, 'P': 100, 'B': 200, 'A': 200, 'K': 100000}
INF = 10 ** 9

def parse_fen(fen):
    parts = fen.split()
    rows = parts[0].split('/')
    board = [None] * 90
    for y, row in enumerate(rows):
        x = 0
        for ch in row:
            if ch.isdigit():
                x += int(ch)
            else:
                board[y * 9 + x] = ch
                x += 1
    turn = 'r' if len(parts) < 2 or parts[1] == 'w' else 'b'
    return board, turn

def to_fen(board, turn):
    rows = []
    for y in range(10):
        row, empty = '', 0
        for x in range(9):
            p = board[y * 9 + x]
            if p is None:
                empty += 1
            else:
                if empty:
                    row += str(empty); empty = 0
                row += p
        if empty:
            row += str(empty)
        rows.append(row)
    return '/'.join(rows) + (' w' if turn == 'r' else ' b')

def color_of(p):
    return 'r' if p.isupper() else 'b'

def in_palace(x, y, color):
    if x < 3 or x > 5:
        return False
    return (7 <= y <= 9) if color == 'r' else (0 <= y <= 2)

def own_half(y, color):
    return y >= 5 if color == 'r' else y <= 4

def pseudo_moves(board, color):
    moves = []
    for i, p in enumerate(board):
        if p is None or color_of(p) != color:
            continue
        x, y = i % 9, i // 9
        t = p.upper()
        def add(nx, ny):
            if 0 <= nx < 9 and 0 <= ny < 10:
                q = board[ny * 9 + nx]
                if q is None or color_of(q) != color:
                    moves.append((i, ny * 9 + nx))
        if t == 'R':
            for dx, dy in ((1,0),(-1,0),(0,1),(0,-1)):
                nx, ny = x + dx, y + dy
                while 0 <= nx < 9 and 0 <= ny < 10:
                    q = board[ny * 9 + nx]
                    if q is None:
                        moves.append((i, ny * 9 + nx))
                    else:
                        if color_of(q) != color:
                            moves.append((i, ny * 9 + nx))
                        break
                    nx += dx; ny += dy
        elif t == 'C':
            for dx, dy in ((1,0),(-1,0),(0,1),(0,-1)):
                nx, ny = x + dx, y + dy
                screen = False
                while 0 <= nx < 9 and 0 <= ny < 10:
                    q = board[ny * 9 + nx]
                    if not screen:
                        if q is None:
                            moves.append((i, ny * 9 + nx))
                        else:
                            screen = True
                    else:
                        if q is not None:
                            if color_of(q) != color:
                                moves.append((i, ny * 9 + nx))
                            break
                    nx += dx; ny += dy
        elif t == 'N':
            for dx, dy, lx, ly in ((1,-2,0,-1),(-1,-2,0,-1),(1,2,0,1),(-1,2,0,1),
                                   (2,-1,1,0),(2,1,1,0),(-2,-1,-1,0),(-2,1,-1,0)):
                if 0 <= x+lx < 9 and 0 <= y+ly < 10 and board[(y+ly)*9 + x+lx] is None:
                    add(x+dx, y+dy)
        elif t == 'B':
            for dx, dy in ((2,2),(2,-2),(-2,2),(-2,-2)):
                nx, ny = x+dx, y+dy
                if 0 <= nx < 9 and 0 <= ny < 10 and own_half(ny, color) \
                        and board[(y+dy//2)*9 + x+dx//2] is None:
                    add(nx, ny)
        elif t == 'A':
            for dx, dy in ((1,1),(1,-1),(-1,1),(-1,-1)):
                if in_palace(x+dx, y+dy, color):
                    add(x+dx, y+dy)
        elif t == 'K':
            for dx, dy in ((1,0),(-1,0),(0,1),(0,-1)):
                if in_palace(x+dx, y+dy, color):
                    add(x+dx, y+dy)
        elif t == 'P':
            fwd = -1 if color == 'r' else 1
            add(x, y+fwd)
            crossed = y <= 4 if color == 'r' else y >= 5
            if crossed:
                add(x-1, y); add(x+1, y)
    return moves

def king_pos(board, color):
    try:
        return board.index('K' if color == 'r' else 'k')
    except ValueError:
        return -1

def is_attacked(board, sq, by):
    """sq 是否被 by 方攻击（含飞将）。"""
    x, y = sq % 9, sq // 9
    # 车/将直线、炮隔子
    for dx, dy in ((1,0),(-1,0),(0,1),(0,-1)):
        nx, ny, screens = x+dx, y+dy, 0
        while 0 <= nx < 9 and 0 <= ny < 10:
            q = board[ny*9+nx]
            if q is not None:
                if screens == 0:
                    if color_of(q) == by and q.upper() in ('R', 'K'):
                        return True
                    screens = 1
                else:
                    if color_of(q) == by and q.upper() == 'C':
                        return True
                    break
            nx += dx; ny += dy
    # 马
    for dx, dy, lx, ly in ((1,-2,0,-1),(-1,-2,0,-1),(1,2,0,1),(-1,2,0,1),
                           (2,-1,1,0),(2,1,1,0),(-2,-1,-1,0),(-2,1,-1,0)):
        hx, hy = x-dx, y-dy  # 马的位置（反推）
        if 0 <= hx < 9 and 0 <= hy < 10:
            q = board[hy*9+hx]
            if q is not None and color_of(q) == by and q.upper() == 'N':
                # 马腿在马与目标之间靠马一侧
                legx, legy = hx+lx, hy+ly
                if board[legy*9+legx] is None:
                    return True
    # 兵
    fwd = -1 if by == 'r' else 1
    # 兵在 sq 后方一格（它向前走到 sq）
    bx, byy = x, y - fwd
    if 0 <= byy < 10:
        q = board[byy*9+bx]
        if q is not None and color_of(q) == by and q.upper() == 'P':
            return True
    crossed_y = y <= 4 if by == 'r' else y >= 5
    if crossed_y:
        for bx in (x-1, x+1):
            if 0 <= bx < 9:
                q = board[y*9+bx]
                if q is not None and color_of(q) == by and q.upper() == 'P':
                    return True
    return False

def legal_moves(board, color):
    opp = 'b' if color == 'r' else 'r'
    kp = king_pos(board, color)
    if kp < 0:
        return []
    kx, ky = kp % 9, kp // 9
    checked = is_attacked(board, kp, opp)
    res = []
    for frm, to in pseudo_moves(board, color):
        captured = board[to]
        if captured is not None and captured.upper() == 'K':
            continue  # 不直接吃将；绝杀靠无合法着判定
        if not checked and frm != kp:
            fx, fy = frm % 9, frm // 9
            tx, ty = to % 9, to // 9
            # 快路径：未被将军时，只有动子可能露将才需检测——
            # 起点/落点在帅的同行/同列（直线遮挡/落子成炮架）
            # 或起点在帅的邻格内（蹩马腿遮挡）
            if fx != kx and fy != ky and tx != kx and ty != ky \
                    and not (abs(fx - kx) <= 1 and abs(fy - ky) <= 1):
                res.append((frm, to))
                continue
        board[to] = board[frm]; board[frm] = None
        nkp = to if frm == kp else kp
        if not is_attacked(board, nkp, opp):
            res.append((frm, to))
        board[frm] = board[to]; board[to] = captured
    return res

def in_check(board, color):
    opp = 'b' if color == 'r' else 'r'
    kp = king_pos(board, color)
    return kp >= 0 and is_attacked(board, kp, opp)

# ---------- 评估（红方视角，正分红优） ----------
def _palace_threat(board, color):
    """对方对 color 九宫的实际威胁等级（第五轮条件化）。
    返回 press：压入九宫区（x2-6、近底线三行）的对方车马炮兵数；
    中路有车（无遮挡）/炮（一炮架）直瞄将帅再 +1。
    无压宫子力且中路无直瞄时 press=0 —— 此时帅在中宫不罚、补仕不奖，
    修第四轮复盘的过矫正（开局无威胁先补仕+帅逃中宫，每盘固定漏分）。"""
    opp = 'b' if color == 'r' else 'r'
    press = 0
    for i, p in enumerate(board):
        if p is None or color_of(p) != opp:
            continue
        x, y = i % 9, i // 9
        near = (y >= 6) if color == 'r' else (y <= 3)
        if near and 2 <= x <= 6 and p.upper() in ('R', 'N', 'C', 'P'):
            press += 1
    kp = king_pos(board, color)
    if kp >= 0 and kp % 9 == 4:
        # 中路直瞄：沿五路向对方方向找第一个子（车）/第二个子（炮）
        step = -9 if color == 'r' else 9
        sq, screens = kp + step, 0
        while 0 <= sq < 90:
            q = board[sq]
            if q is not None:
                if screens == 0:
                    if color_of(q) == opp and q.upper() == 'R':
                        press += 1
                    screens = 1
                else:
                    if color_of(q) == opp and q.upper() == 'C':
                        press += 1
                    break
            sq += step
    return press

def evaluate(board):
    score = 0
    # 统计攻入对方半场的大子，用于组合进攻
    red_attackers = black_attackers = 0
    red_pieces = black_pieces = 0
    # 九宫实际威胁（条件化触发器）与出子统计（出子顺序项）
    threat = {'r': _palace_threat(board, 'r'), 'b': _palace_threat(board, 'b')}
    developed = {'r': 0, 'b': 0}   # 已出动的马/车数
    big_total = sum(1 for p in board if p is not None and p.upper() in ('R', 'N', 'C'))
    opening = big_total >= 10      # 大子基本齐全视为开局/布局阶段
    for i, p in enumerate(board):
        if p is None:
            continue
        x, y = i % 9, i // 9
        t, c = p.upper(), color_of(p)
        v = VAL[t]
        if t == 'P':
            crossed = y <= 4 if c == 'r' else y >= 5
            if crossed:
                # 过河兵渐涨：越接近对方九宫越值钱（底线兵≈小半个马）
                adv = (4 - y) if c == 'r' else (y - 5)
                v += 60 + adv * 30 + (4 - abs(x-4)) * 8
            elif x == 4:
                v += 15  # 中兵
        elif t == 'N':
            # 马活跃度：靠中心、过河加分；蹲家里扣分
            v += (4 - abs(x-4)) * 10
            # 马机动性：可达点越多越活
            mob = 0
            for dx, dy, lx, ly in ((1,-2,0,-1),(-1,-2,0,-1),(1,2,0,1),(-1,2,0,1),(2,-1,1,0),(2,1,1,0),(-2,-1,-1,0),(-2,1,-1,0)):
                if 0 <= x+lx < 9 and 0 <= y+ly < 10 and board[(y+ly)*9+x+lx] is None \
                        and 0 <= x+dx < 9 and 0 <= y+dy < 10:
                    q = board[(y+dy)*9+x+dx]
                    if q is None or color_of(q) != c:
                        mob += 1
            v += mob * 9
            if (c == 'r' and y <= 4) or (c == 'b' and y >= 5):
                v += 55
            home = (y == 9) if c == 'r' else (y == 0)
            if home:
                v -= 65 if opening else 35  # 马不动（开局加重，出子顺序项）
            else:
                developed[c] += 1
                if opening:
                    v += 50  # 开局跳马正分
        elif t == 'C':
            v += (4 - abs(x-4)) * 7
            if x == 4:
                v += 25  # 中炮
            if x in (0, 8):
                v -= 45  # 炮占边线无目标（死炮）
            # 炮抢手数惩罚：炮过河/深入对方底线区且无车马照应（同半场无己方车马）
            crossed = y <= 4 if c == 'r' else y >= 5
            deep = y <= 2 if c == 'r' else y >= 7
            if crossed:
                supported = any(
                    q is not None and color_of(q) == c and q.upper() in ('R', 'N')
                    and ((j // 9) <= 4 if c == 'r' else (j // 9) >= 5)
                    for j, q in enumerate(board))
                if not supported:
                    v -= 120 if deep else 70
        elif t == 'R':
            v += (4 - abs(x-4)) * 5
            # 车机动性：四向可达格数
            mob = 0
            for dx, dy in ((1,0),(-1,0),(0,1),(0,-1)):
                nx, ny = x+dx, y+dy
                while 0 <= nx < 9 and 0 <= ny < 10:
                    mob += 1
                    if board[ny*9+nx] is not None:
                        break
                    nx += dx; ny += dy
            v += mob * 5
            if (c == 'r' and y <= 4) or (c == 'b' and y >= 5):
                v += 40  # 车过河
            corner = (x in (0, 8) and ((c == 'r' and y == 9) or (c == 'b' and y == 0)))
            if corner:
                if opening:
                    v -= 45  # 车未出动（出子顺序项）
            else:
                developed[c] += 1
                if opening:
                    v += 45  # 开局出车正分
        elif t == 'B':
            # 象到中心位（飞象补中）加分
            if x == 4 and y == (7 if c == 'r' else 2):
                v += 60
            # 象堵车路：象在边路底线堵住车出路
            if x in (0, 8) or (x in (2, 6) and ((c == 'r' and y == 9) or (c == 'b' and y == 0))):
                # 检查同侧车是否被堵在角上
                corner = (9*9+0 if c == 'r' else 0) if x <= 2 else (9*9+8 if c == 'r' else 8)
                q = board[corner]
                if q is not None and q.upper() == 'R' and color_of(q) == c:
                    v -= 65
        elif t == 'A':
            # 补仕正分条件化：有实际压宫威胁才奖补仕，无威胁补仕不奖
            # （第四轮：开局无威胁 ply3 先补仕平均漏35cp）
            center_y = 8 if c == 'r' else 1
            home_y = 9 if c == 'r' else 0
            if threat[c] >= 1:
                if x == 4 and y == center_y:
                    v += 90
                elif y != home_y:
                    v += 40
        elif t == 'K':
            if x == 4 and threat[c] >= 1:
                # 帅进中宫条件化：有车炮压境/中路直瞄才罚，威胁越重罚越重；
                # 无威胁帅在五路不罚（起始位不是罚分项，帅也能回中宫）
                v -= 100 if threat[c] == 1 else 200
        if t in ('R', 'N', 'C'):
            if c == 'r':
                red_pieces += 1
                if y <= 4: red_attackers += 1
            else:
                black_pieces += 1
                if y >= 5: black_attackers += 1
        score += v if c == 'r' else -v
    # 牵制（借鉴 eleeye 评价的牵制层）：己子挡在帅与对方车之间，
    # 或作为对方炮的唯一炮架时，活动受限扣分
    for c, sign in (('r', 1), ('b', -1)):
        opp = 'b' if c == 'r' else 'r'
        kp = king_pos(board, c)
        if kp < 0:
            continue
        kx, ky = kp % 9, kp // 9
        for dx, dy in ((1,0),(-1,0),(0,1),(0,-1)):
            nx, ny, first = kx+dx, ky+dy, None
            while 0 <= nx < 9 and 0 <= ny < 10:
                q = board[ny*9+nx]
                if q is not None:
                    if first is None:
                        first = (nx, ny, q)
                    else:
                        if color_of(q) == opp and q.upper() in ('R', 'C'):
                            fx, fy, fq = first
                            if color_of(fq) == c and fq.upper() in ('R', 'N', 'C'):
                                score -= sign * (90 if q.upper() == 'R' else 60)
                        break
                nx += dx; ny += dy
    # 悬子惩罚：车马炮被攻击且无己方保护，按价值三成扣分
    for i, p in enumerate(board):
        if p is None or p.upper() not in ('R', 'N', 'C'):
            continue
        c = color_of(p)
        opp = 'b' if c == 'r' else 'r'
        if is_attacked(board, i, opp) and not is_attacked(board, i, c):
            pen = VAL[p.upper()] * 3 // 10
            score += -pen if c == 'r' else pen
    # 组合进攻：多个大子同时压对方半场，超线性加分；孤子深入不加
    if red_attackers >= 2:
        score += (red_attackers - 1) * 70
    if black_attackers >= 2:
        score -= (black_attackers - 1) * 70
    # 九宫安全（权重翻倍+）：仕象完整度按大子计价、拆损超线性扣分、
    # 对方压宫子力超线性扣分（组合防守）、帅逃逸格
    for c, sign in (('r', 1), ('b', -1)):
        opp = 'b' if c == 'r' else 'r'
        guards = sum(1 for p in board if p is not None and color_of(p) == c and p.upper() in ('A', 'B'))
        advisors = sum(1 for p in board if p is not None and color_of(p) == c and p.upper() == 'A')
        # 每只仕象在场 +45（原12）；缺失超线性：缺1扣70、缺2扣190、缺3扣360、缺4扣580
        score += sign * guards * 70
        missing = 4 - guards
        score -= sign * missing * missing * 80
        if advisors == 0:
            score -= sign * 180  # 双仕全失，九宫门户大开
        # 对方大子/过河兵压入我方九宫区（x2-6 且近底线三行）计数
        press = 0
        for i, p in enumerate(board):
            if p is None or color_of(p) != opp:
                continue
            x, y = i % 9, i // 9
            near = (y >= 6) if c == 'r' else (y <= 3)
            if near and 2 <= x <= 6 and p.upper() in ('R', 'N', 'C', 'P'):
                press += 1
        if press:
            # 1子压宫扣50，2子扣170，3子扣360（组合进攻对称防守）
            score -= sign * press * press * 65
            # 仕象不全时压宫更致命
            score -= sign * press * missing * 50
        kp = king_pos(board, c)
        if kp >= 0:
            kx, ky = kp % 9, kp // 9
            # 残局帅占中路再重扣（条件化：有压宫威胁才叠加）
            total_big = red_pieces + black_pieces
            if kx == 4 and total_big <= 6 and threat[c] >= 1:
                score -= sign * 170
            # 帅逃逸格：九宫内相邻空格越多越安全
            escapes = 0
            for dx, dy in ((1,0),(-1,0),(0,1),(0,-1)):
                nx, ny = kx+dx, ky+dy
                if in_palace(nx, ny, c) and board[ny*9+nx] is None:
                    escapes += 1
            score += sign * escapes * 20
    # 优势压迫：领先一方鼓励子力前压（由 attackers 项体现），此处给领先方小额进取分
    if score > 300:
        score += red_attackers * 15
    elif score < -300:
        score -= black_attackers * 15
    return score

def order_moves(board, moves, color):
    def key(m):
        frm, to = m
        cap = board[to]
        s = 0
        if cap is not None:
            s = 10 * VAL[cap.upper()] - VAL[board[frm].upper()] // 10
            # 贪吃惩罚：吃小子且深入对方半场、己方九宫被压时降序（评估层再扣）
            if VAL[cap.upper()] <= 60 and board[frm].upper() in ('R', 'C'):
                s -= 150
            # 贪吃扩到吃仕象：车炮冲对方底线区吃仕象降序，吃完九宫空虚被反杀的老剧本
            if cap.upper() in ('A', 'B') and board[frm].upper() in ('R', 'C'):
                ty = to // 9
                deep = (color == 'r' and ty <= 2) or (color == 'b' and ty >= 7)
                if deep:
                    s -= 260
        return -s
    return sorted(moves, key=key)

class Engine:
    """v5.1 搜索：置换表 + 杀手/历史排序 + 将军延伸 + 晚着削减(LMR)
    + 静态搜索增量剪枝。depth 可到 4。"""
    def __init__(self, depth=4, time_limit=4.0):
        self.depth = depth
        self.time_limit = time_limit
        self.nodes = 0
        self.tt = {}
        self.killers = {}
        self.history = {}
        self.deadline = None

    def _order(self, board, moves, color, ply, tt_move=None):
        killers = self.killers.get(ply, ())
        scored = []
        for frm, to in moves:
            cap = board[to]
            if (frm, to) == tt_move:
                s = 10 ** 7
            elif cap is not None:
                s = 100000 + 10 * VAL[cap.upper()] - VAL[board[frm].upper()] // 10
                if VAL[cap.upper()] <= 60 and board[frm].upper() in ('R', 'C'):
                    s -= 150
                if cap.upper() in ('A', 'B') and board[frm].upper() in ('R', 'C'):
                    ty = to // 9
                    if (color == 'r' and ty <= 2) or (color == 'b' and ty >= 7):
                        s -= 260
            elif (frm, to) in killers:
                s = 90000
            else:
                s = self.history.get((color, frm, to), 0)
            scored.append((-s, frm, to))
        scored.sort()
        return [(frm, to) for _, frm, to in scored]

    def search(self, board, color, depth, alpha, beta, ply):
        self.nodes += 1
        if self.deadline is not None and (self.nodes & 2047) == 0 \
                and time.time() > self.deadline:
            raise TimeoutError
        if ply > 0:
            # 将军延伸：被将军时多算一层，治杀招盲区
            if depth == 0 and in_check(board, color):
                depth = 1
        moves = legal_moves(board, color)
        if not moves:
            return -100000 + ply  # 绝杀/困毙判负
        if depth == 0:
            return self.qsearch(board, color, alpha, beta, ply)
        alpha0 = alpha
        key = (tuple(board), color)
        ent = self.tt.get(key)
        tt_move = None
        if ent is not None:
            ed, ev, eflag, tt_move = ent
            if ed >= depth and ply > 0:
                if eflag == 0:
                    return ev
                if eflag == 1 and ev >= beta:
                    return ev
                if eflag == 2 and ev <= alpha:
                    return ev
        opp = 'b' if color == 'r' else 'r'
        # 空着裁剪（NMP，eleeye/Stockfish 同款思路）：非将军、深度足够、
        # 静态分已超 beta 且大子尚存时，跳过一手让对方走仍截断则剪枝。
        # 残局大子少时禁用，防逼着（zugzwang）误剪。
        if depth >= 3 and ply > 0 and beta < 90000 and not in_check(board, color):
            big = sum(1 for p in board if p is not None
                      and color_of(p) == color and p.upper() in ('R', 'N', 'C'))
            if big >= 3:
                static = evaluate(board) * (1 if color == 'r' else -1)
                if static >= beta:
                    val = -self.search(board, opp, depth - 3, -beta, -beta + 1, ply + 1)
                    if val >= beta:
                        return beta
        best, bestm = -INF, moves[0]
        for i, (frm, to) in enumerate(self._order(board, moves, color, ply, tt_move)):
            cap = board[to]
            board[to] = board[frm]; board[frm] = None
            if i == 0:
                val = -self.search(board, opp, depth - 1, -beta, -alpha, ply + 1)
            else:
                # LMR：晚到的安静着先减一层零窗口试探
                if i >= 6 and depth >= 3 and cap is None and ply > 0:
                    val = -self.search(board, opp, depth - 2, -alpha - 1, -alpha, ply + 1)
                else:
                    # PVS 零窗口试探
                    val = -self.search(board, opp, depth - 1, -alpha - 1, -alpha, ply + 1)
                if alpha < val < beta:
                    val = -self.search(board, opp, depth - 1, -beta, -alpha, ply + 1)
            board[frm] = board[to]; board[to] = cap
            if val > best:
                best, bestm = val, (frm, to)
            if best > alpha:
                alpha = best
            if alpha >= beta:
                if cap is None:
                    ks = self.killers.setdefault(ply, [])
                    if (frm, to) not in ks:
                        ks.insert(0, (frm, to))
                        del ks[2:]
                    hk = (color, frm, to)
                    self.history[hk] = self.history.get(hk, 0) + depth * depth
                break
        flag = 2 if best <= alpha0 else (1 if best >= beta else 0)
        if len(self.tt) < 400000:
            self.tt[key] = (depth, best, flag, bestm)
        return best

    def qsearch(self, board, color, alpha, beta, ply):
        self.nodes += 1
        if self.deadline is not None and (self.nodes & 2047) == 0 \
                and time.time() > self.deadline:
            raise TimeoutError
        stand = evaluate(board) * (1 if color == 'r' else -1)
        if stand >= beta:
            return beta
        if stand > alpha:
            alpha = stand
        if ply > 24:
            return alpha
        opp = 'b' if color == 'r' else 'r'
        caps = [m for m in legal_moves(board, color) if board[m[1]] is not None]
        for frm, to in self._order(board, caps, color, ply):
            cap = board[to]
            # 增量剪枝：吃子价值+余量都够不到 alpha 就跳过
            if stand + VAL[cap.upper()] + 200 < alpha:
                continue
            # SEE 近似：大子吃小子且落点对方有根、己方无根，多半亏子跳过
            if VAL[board[frm].upper()] > VAL[cap.upper()] + 150 \
                    and is_attacked(board, to, opp) and not is_attacked(board, to, color):
                continue
            board[to] = board[frm]; board[frm] = None
            val = -self.qsearch(board, opp, -beta, -alpha, ply + 1)
            board[frm] = board[to]; board[to] = cap
            if val >= beta:
                return beta
            if val > alpha:
                alpha = val
        return alpha

    def best_move(self, board, color, seen=None):
        board = board[:]  # 超时中断可能留下未还原的内层着法，隔离副本
        self.nodes = 0
        self.tt.clear(); self.killers.clear(); self.history.clear()
        moves = legal_moves(board, color)
        if not moves:
            return None, -100000
        opp = 'b' if color == 'r' else 'r'
        ordered = self._order(board, moves, color, 0)
        bestm, best = ordered[0], -INF
        self.deadline = time.time() + self.time_limit if self.time_limit else None
        try:
            for d in range(1, self.depth + 1):
                alpha, cur_best, cur_m = -INF, -INF, ordered[0]
                scores = []
                for frm, to in ordered:
                    cap = board[to]
                    board[to] = board[frm]; board[frm] = None
                    try:
                        val = -self.search(board, opp, d - 1, -INF, -alpha, 1)
                        # 防重复：占优/等势时走进已出现局面重罚（落后时保留求和）
                        if seen and val > -50 and to_fen(board, opp) in seen:
                            val -= 600
                    finally:
                        board[frm] = board[to]; board[to] = cap
                    scores.append((val, (frm, to)))
                    if val > cur_best:
                        cur_best, cur_m = val, (frm, to)
                    if cur_best > alpha:
                        alpha = cur_best
                bestm, best = cur_m, cur_best
                ordered = [m for _, m in sorted(scores, key=lambda x: -x[0])]
                if self.deadline and time.time() > self.deadline:
                    break
        except TimeoutError:
            pass
        finally:
            self.deadline = None
        return bestm, best

def sq_to_uci(sq):
    return chr(ord('a') + sq % 9) + str(9 - sq // 9)

def uci_to_sq(s):
    return (9 - int(s[1])) * 9 + (ord(s[0]) - ord('a'))

def move_to_uci(m):
    return sq_to_uci(m[0]) + sq_to_uci(m[1])

def uci_to_move(s):
    return (uci_to_sq(s[:2]), uci_to_sq(s[2:4]))

def perft(board, color, depth):
    if depth == 0:
        return 1
    opp = 'b' if color == 'r' else 'r'
    n = 0
    for frm, to in legal_moves(board, color):
        cap = board[to]
        board[to] = board[frm]; board[frm] = None
        n += perft(board, opp, depth-1)
        board[frm] = board[to]; board[to] = cap
    return n

if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'perft':
        b, t = parse_fen(START_FEN)
        for d in (1, 2, 3):
            t0 = time.time()
            print(d, perft(b, t, d), round(time.time()-t0, 2), 's')
    elif len(sys.argv) > 1 and sys.argv[1] == 'selftest':
        b, t = parse_fen(START_FEN)
        eng = Engine(depth=3)
        t0 = time.time()
        m, s = eng.best_move(b, 'b') if False else (None, None)
        # 黑方在红炮二平五之后应招
        b2, _ = parse_fen(START_FEN)
        frm, to = uci_to_move('h2e2')  # 炮二平五（红右炮到中）
        b2[to] = b2[frm]; b2[frm] = None
        m, s = eng.best_move(b2, 'b')
        print('black reply to 炮二平五:', move_to_uci(m), 'score', s,
              'nodes', eng.nodes, 'time', round(time.time()-t0, 2))
