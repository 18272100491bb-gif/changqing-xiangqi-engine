#!/usr/bin/env python3
"""v5.20 = v5.18 + v5.19 三项根选着改动修三处错（评估一字未动，
v5.18 全部机制保留）：第二十六轮实锤 v5.19 净回退（执黑坏手
3→5）——①截断封顶方向反了：未打实者被封顶到已打实最高分，人为
制造 6-8 人假同分带，独走 +2 路径被挤掉（#0/#32/s4#39 因此回
坏）；②salvage 确认集（前 3）小于回退可选集，好选项被关门外
（#38）；③+3 门槛 100 定高（#7 实测压分 85/65 都够不着）。
v5.20 修正：①截断保留（带 >6 时 A 只打实前 6、截止 55%、B
保底），未打实者封顶改到带底之下（min(已打实最低分-1, 已打实
最高分-11)），绝不许抬进带内，group 判定回到打实分口径；
②salvage 选择加全池 threat 保守序挑战：确认集首选被全池首选
（threat 不高、分数不低）压过时改选全池首选，可选集不小于回
退原可选集；③门槛按实测重定：独走 +2 压分 >60 触发 +3，次名
补确认门槛降到压分 >100（#11 的 126 够得着）。
v5.18 = v5.17 + 第二十四轮探针结论的两项搜索/选着层改动（评估一字
未动，v5.17 的根复核升格/候选池 top-12/回退保守排序全部保留）：
第二十四轮实锤：v5.17 剩余 6 局执黑坏手全部 group=1 独走型——坏手经
A 阶段打实后仍是唯一首选，+1 确认照样判它最好；其中 #0/#7/#11 是
leak≈9900 一步判杀型（杀着在 mate_scan 1 层视界外），#13/#32 静步
自陷，#41 结构性已死局（不计选着失败）。改动：
①mate_scan 纵深扩 2 层（_root_select 新增 C 阶段，A 后 B 前）：
对 A 阶段打实后的同分带候选逐个查"对方 2 层内必杀"——存在对方
着法 o1（将军或静步成杀前兆）使我方一切合法应着之后对方都有一
步绝杀（_mate_threat==2），或 o1 本身令我方无合法着（绝杀/困毙），
即判该候选带必杀威胁并硬否决、移出 B 阶段与最终选择；候选自己
先成杀（对方无合法着）不否决。否决是证明而非分数：C 阶段超时
只停未扫候选，已证否决保留（与 A/B 的分数原子作废不同，布尔
证明不掺半成品）；整带被否决时按分数序向池内扩展扫描，直到找到
未被否决者或预算耗尽；全池皆否决则忽略否决按原规则选（局已
必败）。预算重排：主搜索 50%、A 截止 68%、C 截止 80%、B 截止
100%（总时限仍 8s 硬顶）。
②group=1 独走 +2 确认：B 阶段同分带只剩 1 个候选时，该首选的确认
深度从 completed+1 升到 completed+2（只对首选 1 个，成本有界）；
带外反超补确认仍 +1。
v5.17 = v5.16 + 第二十三轮执黑复盘结论的根选着层升格（评估一字未动）：
病灶实锤：正招不在根候选 top-8 占 10/13（失败在主搜索根排序层）、
同深度复核只给泡沫盖章（复核后带塌缩到只剩坏手 10/13）、+1 深度深挖
在 13 个不归点 0 次触发（带收至 1 个就不再深挖）、#43 复核超时回退
按 scout 生成序在同分平台上抓了坏手。改动（均在 _root_select 与预算）：
①候选池 top-8→top-12，池内全员先全窗重搜打实精确分（A 阶段，
深度=completed），同分带与截断按精确分排，不用 PVS 上界分；
②复核升格：同分带（≤10cp）候选一律 +1 深度复核（B 阶段），不再等
"仍同分（组≤4）"才触发；带收至 1 个、首选独走时首选同样过 +1 复核
确认；复核后若带外候选反超成首选，对它补一次 +1 确认（至多 1 个）；
③预算重切分（总时限 6s→8s）：主搜索 50%、A 阶段截止 72%、B 阶段
截止 100% 硬顶；每阶段原子性保留——阶段内任一候选超时整阶段作废，
退回上一阶段完整分数，半成品不许混入排序；
④回退保守排序：A/B 两阶段都没产出可用分数时，最终选择改按 threat
最低优先（同 threat 比分数）在整个池上选，不用同分带+scout 生成序。
mate_scan 改型与 v5.16 逐字一致（threat=2 硬否决、threat=1 同分带
次级键）；杀棋纵深扫描（mate_scan 扩 2 层）本轮不做，留 v5.18 候选。
v5.16 = v5.15 + 第十九轮复盘/深度探针结论的根选着层三项（评估一字未动）：
①mate_scan 改型：threat=2 维持硬否决；threat=1 取消 350 罚分，降为同分带
（≤10cp）内的次级排序键（同分优先 threat 低者）——依据：threat=1 罚分在同分
平台上锁死正招、放行静步毒着（关扫描翻转率 84-87% vs 开扫描 60%）；
②根同分平台打破：与最高分差距 ≤10cp 的候选组全窗重搜取精确分（同深度），
仍同分（组≤4）再 +1 深度重搜——治同分平台盲选（14 条 tie-flip、#22/#39 型）；
③基线 depth5→6、单步时限 4s→6s（depth7 实测无增益不上）。
第二十一轮预算保护（第二十轮探针 #44 故障：主搜索吃满 6.0s 顶格，复核与
主搜索共用同一 deadline，复核组 6 个只跑完 4 个被截断，半成品精确分打乱
顺序、坏手登顶）：mate_scan 开时主搜索 deadline 提前到总时限的 72%，
剩余 28% 专留复核，复核 deadline 仍为硬顶 t_start+总时限；复核（含 +1
深度深挖）任一步超时则整组精确分作废、回退 scout 排序——半成品精确分
不许混入排序。评估与 mate_scan 改型逐字未动，总口径仍 depth6/6s。
v5.15 = v5.14 + 第十五轮复盘清单逐项探针后保留的改动（逐项可消融，
开关见 _AB/_NEW 与 Engine(tt_mode/mate_scan)）：
①去泡沫二期：bench_v515 校准定位的第二泡沫源单项（结果见报告第十六轮）；
②防杀盲：根节点杀棋威胁扫描（mate_scan，探针局 blk3#2/blk3#31/blk2#44）；
③马/象位置项（_NEW 'deepknight'）；④吃子回扣（_NEW 'caprebate'）；
⑤TT 定长化（tt_mode='flat'，设计 v515-tt-design-2026-12-15.md）。
v5.14 = v5.13 + 评估去泡沫单项：删九宫安全块三重计数（守子 g*70 与缺守 missing^2*80 双重计数、压宫 pr^2*65+pr*missing*50 平方放大、无仕 -180 三重计数）；仕象子力值/帅受威胁罚/逃逸格/残局中路罚保留，搜索同 v5.13。依据：78局复盘6781局面离线校准（bench_v514_defoam.py），与Pikafish depth16评估 Pearson 0.195->0.591、校准MAE 337->279、自评均值泡沫+2002->+643。Q13 病灶=贪攻有评估依据：压宫平方项奖励孤子深入。
v5.13 = v5.8 基线（评估一字不改）+ 搜索层单项：qsearch 被将军时
禁止 stand-pat、生成全部应将着（无应着判绝杀分）。依据 Q13 复盘：
78 局大漏手大量一手走到 mate 分，旧 qsearch 被将仍可 stand-pat 且
只看吃子，叶节点看不见绝杀/困毙威胁（将军延伸只在 depth==0 入口，
qsearch 递归层无此保护）。逐项可消融：与 v5.8 唯一差异即此。
v5.8 = v5.6 基线 + 第七轮验证有效的帅步项 + 仕象早动管束（棋理Q1/Q4）
原 v5.6 = v5.4 基线（时限4s、防重复罚400）+ 提速 + 自建小开局库。
提速（不改评估语义，评估公式与 v5.4 逐项一致）：
预置着法/射线/马腿表、evaluate 单趟收集子力+攻击图一次算清悬子、
Zobrist 增量哈希作置换表键、qsearch 只生成吃子着、TT 先探后生成着法、
has_legal_move 早退判绝杀。目标 depth5 在 4s 时限内打实。
开局库：自建通用开局线（中炮对屏风马/反宫马/顺炮/列炮/飞象/士角炮/
卒底炮、兵三/兵七进一等），只借鉴通用开局思路，未复制他人代码/数据。
复刻棋王档思路的 Python 象棋引擎：alpha-beta + 评估。
评估项：子力、位置、九宫安全、马活跃度、贪吃惩罚、组合进攻、
帅不进中宫、象不堵车路、优势压迫。
坐标：x=0..8（左到右），y=0..9（上黑方底线到下红方底线）。
红大写、黑小写：R车 N马 B象/相 A士/仕 K将/帅 C炮 P卒/兵。
UCI 坐标：file a-i 对应 x0-8，rank 0-9 对应 y9-y0（红方视角底线为0）。
"""
import sys, time, random, os
from array import array as _array

# v5.15 探针开关：_AB=被消融（关闭）的 v5.14 评估项组；_NEW=启用的新项组。
# 默认全关/全开与最终定版一致；探针脚本用环境变量切换做单项消融。
_AB = frozenset(x for x in os.environ.get('EVAL_ABLATE', '').split(',') if x)
_NEW = frozenset(x for x in os.environ.get('EVAL_NEW',
    '').split(',') if x)
# 定版（第十六轮探针结论）：③deepknight、④caprebate 探针均未过，默认全关；
# ①去泡沫二期消融未定位到单一泡沫源项，评估与 v5.14 完全一致；
# 保留项 = ②mate_scan（Engine 默认开）+ ⑤flat TT（Engine 默认）。

START_FEN = "rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C5C1/9/RNBAKABNR w"
# v5.2 子力重标：车≈双马/马炮，兵过河渐涨（原车600/兵60 换子判断失真）
VAL = {'R': 900, 'N': 450, 'C': 450, 'P': 100, 'B': 200, 'A': 200, 'K': 100000}
INF = 10 ** 9

# ---------- v5.6 预置表 ----------
RED = frozenset('RNBAKCP')
TYPE = {p: p.upper() for p in 'rnbakcpRNBAKCP'}
VALP = {p: VAL[p.upper()] for p in 'rnbakcpRNBAKCP'}
BIG = frozenset('RNCrnc')
SQ_X = [i % 9 for i in range(90)]
SQ_Y = [i // 9 for i in range(90)]
RAYS = []
KNIGHT_DEST = []
KNIGHT_ATTACKERS = [[] for _ in range(90)]
BISHOP_DEST = {'r': [], 'b': []}
ADVISOR_DEST = {'r': [], 'b': []}
KING_DEST = {'r': [], 'b': []}
PAWN_DEST = {'r': [], 'b': []}
for _i in range(90):
    _x, _y = _i % 9, _i // 9
    _rays = []
    for _dx, _dy in ((1,0),(-1,0),(0,1),(0,-1)):
        _ray, _nx, _ny = [], _x+_dx, _y+_dy
        while 0 <= _nx < 9 and 0 <= _ny < 10:
            _ray.append(_ny*9+_nx); _nx += _dx; _ny += _dy
        _rays.append(tuple(_ray))
    RAYS.append(tuple(_rays))
    _kd = []
    for _dx,_dy,_lx,_ly in ((1,-2,0,-1),(-1,-2,0,-1),(1,2,0,1),(-1,2,0,1),
                             (2,-1,1,0),(2,1,1,0),(-2,-1,-1,0),(-2,1,-1,0)):
        if 0 <= _x+_dx < 9 and 0 <= _y+_dy < 10 and 0 <= _x+_lx < 9 and 0 <= _y+_ly < 10:
            _kd.append(((_y+_dy)*9+_x+_dx, (_y+_ly)*9+_x+_lx))
    KNIGHT_DEST.append(tuple(_kd))
    for _dest, _leg in _kd:
        KNIGHT_ATTACKERS[_dest].append((_i, _leg))
    for _c in ('r','b'):
        _bd = []
        for _dx,_dy in ((2,2),(2,-2),(-2,2),(-2,-2)):
            _nx,_ny = _x+_dx,_y+_dy
            if 0 <= _nx < 9 and 0 <= _ny < 10 and ((_ny>=5) if _c=='r' else (_ny<=4)):
                _bd.append((_ny*9+_nx, (_y+_dy//2)*9+_x+_dx//2))
        BISHOP_DEST[_c].append(tuple(_bd))
        ADVISOR_DEST[_c].append(tuple((_y+_dy)*9+_x+_dx for _dx,_dy in ((1,1),(1,-1),(-1,1),(-1,-1))
            if 3 <= _x+_dx <= 5 and ((7<=_y+_dy<=9) if _c=='r' else (0<=_y+_dy<=2))))
        KING_DEST[_c].append(tuple((_y+_dy)*9+_x+_dx for _dx,_dy in ((1,0),(-1,0),(0,1),(0,-1))
            if 3 <= _x+_dx <= 5 and ((7<=_y+_dy<=9) if _c=='r' else (0<=_y+_dy<=2))))
        _fwd = -1 if _c=='r' else 1
        _pd = []
        if 0 <= _y+_fwd < 10:
            _pd.append((_y+_fwd)*9+_x)
        if (_y<=4 if _c=='r' else _y>=5):
            if _x>0: _pd.append(_y*9+_x-1)
            if _x<8: _pd.append(_y*9+_x+1)
        PAWN_DEST[_c].append(tuple(_pd))
KNIGHT_ATTACKERS = [tuple(v) for v in KNIGHT_ATTACKERS]
_rng = random.Random(20261215)
ZOBRIST = {p: [_rng.getrandbits(64) for _ in range(90)] for p in 'rnbakcpRNBAKCP'}
ZOBRIST_SIDE = _rng.getrandbits(64)

# ---------- 等语义提速预置表（只把原公式的静态部分预计算，权重/条件不变） ----------
_time = time.time
SQ_XY = tuple((i % 9, i // 9) for i in range(90))
BISHOP_DEST_R, BISHOP_DEST_B = BISHOP_DEST['r'], BISHOP_DEST['b']
ADVISOR_DEST_R, ADVISOR_DEST_B = ADVISOR_DEST['r'], ADVISOR_DEST['b']
KING_DEST_R, KING_DEST_B = KING_DEST['r'], KING_DEST['b']
PAWN_DEST_R, PAWN_DEST_B = PAWN_DEST['r'], PAWN_DEST['b']
# PAWN_ATTACKERS[by][sq] = 能攻击 sq 的 by 方兵所在格（同 is_attacked 兵逻辑）
PAWN_ATTACKERS = {'r': [], 'b': []}
for _i in range(90):
    _x, _y = _i % 9, _i // 9
    for _c in ('r', 'b'):
        _src = []
        _byy = _y + 1 if _c == 'r' else _y - 1
        if 0 <= _byy < 10:
            _src.append(_byy * 9 + _x)
        if (_y <= 4 if _c == 'r' else _y >= 5):
            if _x > 0:
                _src.append(_i - 1)
            if _x < 8:
                _src.append(_i + 1)
        PAWN_ATTACKERS[_c].append(tuple(_src))
PAWN_ATTACKERS_R, PAWN_ATTACKERS_B = PAWN_ATTACKERS['r'], PAWN_ATTACKERS['b']
# FAR_FROM_KING[kp][sq]: sq 与帅不同行不同列且不贴帅；OFF_LINE[kp][sq]: 不同行不同列
FAR_FROM_KING = []
OFF_LINE = []
for _kp in range(90):
    _kx, _ky = _kp % 9, _kp // 9
    FAR_FROM_KING.append(bytes(
        1 if (i % 9 != _kx and i // 9 != _ky
              and not (abs(i % 9 - _kx) <= 1 and abs(i // 9 - _ky) <= 1)) else 0
        for i in range(90)))
    OFF_LINE.append(bytes(
        1 if (i % 9 != _kx and i // 9 != _ky) else 0 for i in range(90)))
# evaluate 静态分/动态项系数表：_BASE[p][i] 含子力+无条件位置分；
# 其余表只编码原条件里与局面无关的部分，动态条件（opening/threat/support/
# total_big/mob/堵车）仍在 evaluate 里按原公式判断。
_BASE, _C_PEN, _R_CORNER = {}, {}, {}
_B_EARLY, _B_BLOCK, _A_BONUS, _A_EARLY, _K_HOME, _K_ADV = {}, {}, {}, {}, {}, {}
_HANG_PEN = {p: VALP[p] * 3 // 10 for p in 'RNCrnc'}
_CAPREBATE = {'R': 70, 'N': 50, 'C': 50, 'r': 70, 'n': 50, 'c': 50}
for _p in 'rnbakcpRNBAKCP':
    _red = _p in 'RNBAKCP'
    _t = TYPE[_p]
    _base, _cpen, _rcorner = [], [], []
    _bearly, _bblock, _abonus, _aearly, _khome, _kadv = [], [], [], [], [], []
    for _i in range(90):
        _x, _y = _i % 9, _i // 9
        _v = VAL[_t]
        _cp = _rc = _be = _ae = _kh = 0
        _bb, _ab, _ka = -1, 0, 0
        if _t == 'P':
            if (_y <= 4 if _red else _y >= 5):
                _adv = (4 - _y) if _red else (_y - 5)
                _v += 60 + _adv * 30 + (4 - abs(_x - 4)) * 8
            elif _x == 4:
                _v += 15
        elif _t == 'N':
            _v += (4 - abs(_x - 4)) * 10
            if (_y <= 4 if _red else _y >= 5):
                _v += 55
        elif _t == 'C':
            _v += (4 - abs(_x - 4)) * 7
            if _x == 4:
                _v += 25
            if _x in (0, 8):
                _v -= 45
            if (_y <= 4 if _red else _y >= 5):
                _cp = 120 if (_y <= 2 if _red else _y >= 7) else 70
        elif _t == 'R':
            _v += (4 - abs(_x - 4)) * 5
            if (_y <= 4 if _red else _y >= 5):
                _v += 40
            _rc = 1 if (_x in (0, 8)
                        and _y == (9 if _red else 0)) else 0
        elif _t == 'B':
            _center = _x == 4 and _y == (7 if _red else 2)
            if _center:
                _v += 60
            _home_b = _x in (2, 6) and _y == (9 if _red else 0)
            _be = 0 if (_home_b or _center) else 1
            if _x in (0, 8) or (_x in (2, 6)
                                and _y == (9 if _red else 0)):
                _bb = (81 if _red else 0) if _x <= 2 else (89 if _red else 8)
        elif _t == 'A':
            _cy = 8 if _red else 1
            _hy = 9 if _red else 0
            _ab = 90 if (_x == 4 and _y == _cy) else (40 if _y != _hy else 0)
            _ae = 0 if (_x in (3, 5) and _y == _hy) else 1
        elif _t == 'K':
            _kh = 1 if (_x == 4 and _y == (9 if _red else 0)) else 0
            _ka = ((9 - _y) if _red else _y) * 45 + (35 if _x == 4 else 0)
        _base.append(_v); _cpen.append(_cp); _rcorner.append(_rc)
        _bearly.append(_be); _bblock.append(_bb); _abonus.append(_ab)
        _aearly.append(_ae); _khome.append(_kh); _kadv.append(_ka)
    _BASE[_p] = tuple(_base); _C_PEN[_p] = tuple(_cpen)
    _R_CORNER[_p] = bytes(_rcorner); _B_EARLY[_p] = bytes(_bearly)
    _B_BLOCK[_p] = tuple(_bblock); _A_BONUS[_p] = tuple(_abonus)
    _A_EARLY[_p] = bytes(_aearly); _K_HOME[_p] = bytes(_khome)
    _K_ADV[_p] = tuple(_kadv)

def zobrist(board, color):
    h = ZOBRIST_SIDE if color == 'b' else 0
    for i, p in enumerate(board):
        if p is not None:
            h ^= ZOBRIST[p][i]
    return h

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

def pseudo_moves(board, color, captures_only=False):
    moves = []
    append = moves.append
    rays = RAYS
    knight_dest = KNIGHT_DEST
    if color == 'r':
        own, enemy = 'RNBAKCP', 'rnbakcp'
        bishop_dest, advisor_dest = BISHOP_DEST_R, ADVISOR_DEST_R
        king_dest, pawn_dest = KING_DEST_R, PAWN_DEST_R
    else:
        own, enemy = 'rnbakcp', 'RNBAKCP'
        bishop_dest, advisor_dest = BISHOP_DEST_B, ADVISOR_DEST_B
        king_dest, pawn_dest = KING_DEST_B, PAWN_DEST_B
    for i, p in enumerate(board):
        if p is None or p not in own:
            continue
        if p in 'Rr':
            for ray in rays[i]:
                for to in ray:
                    q = board[to]
                    if q is None:
                        if not captures_only:
                            append((i, to))
                    else:
                        if q in enemy:
                            append((i, to))
                        break
        elif p in 'Cc':
            for ray in rays[i]:
                screen = False
                for to in ray:
                    q = board[to]
                    if not screen:
                        if q is None:
                            if not captures_only:
                                append((i, to))
                        else:
                            screen = True
                    elif q is not None:
                        if q in enemy:
                            append((i, to))
                        break
        elif p in 'Nn':
            for to, leg in knight_dest[i]:
                if board[leg] is None:
                    q = board[to]
                    if q is None:
                        if not captures_only:
                            append((i, to))
                    elif q in enemy:
                        append((i, to))
        elif p in 'Bb':
            for to, eye in bishop_dest[i]:
                if board[eye] is None:
                    q = board[to]
                    if q is None:
                        if not captures_only:
                            append((i, to))
                    elif q in enemy:
                        append((i, to))
        elif p in 'Aa':
            for to in advisor_dest[i]:
                q = board[to]
                if q is None:
                    if not captures_only:
                        append((i, to))
                elif q in enemy:
                    append((i, to))
        elif p in 'Kk':
            for to in king_dest[i]:
                q = board[to]
                if q is None:
                    if not captures_only:
                        append((i, to))
                elif q in enemy:
                    append((i, to))
        else:  # P/p
            for to in pawn_dest[i]:
                q = board[to]
                if q is None:
                    if not captures_only:
                        append((i, to))
                elif q in enemy:
                    append((i, to))
    return moves

def king_pos(board, color):
    try:
        return board.index('K' if color == 'r' else 'k')
    except ValueError:
        return -1

def is_attacked(board, sq, by):
    """sq 是否被 by 方攻击（含飞将）。语义与 v5.4 一致（不含仕象攻击）。"""
    if by == 'r':
        rook, king, cannon, horse, pawn = 'R', 'K', 'C', 'N', 'P'
        pawn_src = PAWN_ATTACKERS_R[sq]
    else:
        rook, king, cannon, horse, pawn = 'r', 'k', 'c', 'n', 'p'
        pawn_src = PAWN_ATTACKERS_B[sq]
    for ray in RAYS[sq]:
        screens = 0
        for to in ray:
            q = board[to]
            if q is not None:
                if screens == 0:
                    if q == rook or q == king:
                        return True
                    screens = 1
                else:
                    if q == cannon:
                        return True
                    break
    for hsq, leg in KNIGHT_ATTACKERS[sq]:
        if board[hsq] == horse and board[leg] is None:
            return True
    for psq in pawn_src:
        if board[psq] == pawn:
            return True
    return False

def _legal_filter(board, color, cand, checked=None):
    opp = 'b' if color == 'r' else 'r'
    try:
        kp = board.index('K' if color == 'r' else 'k')
    except ValueError:
        return []
    if checked is None:
        checked = is_attacked(board, kp, opp)
    res = []
    append = res.append
    far = FAR_FROM_KING[kp]
    off = OFF_LINE[kp]
    attacked = is_attacked
    for frm, to in cand:
        captured = board[to]
        if captured is not None and captured in 'Kk':
            continue
        if not checked and frm != kp and far[frm] and off[to]:
            append((frm, to))
            continue
        board[to] = board[frm]; board[frm] = None
        nkp = to if frm == kp else kp
        if not attacked(board, nkp, opp):
            append((frm, to))
        board[frm] = board[to]; board[to] = captured
    return res

def legal_moves(board, color, checked=None):
    return _legal_filter(board, color, pseudo_moves(board, color), checked)

def legal_captures(board, color, checked=None):
    return _legal_filter(board, color, pseudo_moves(board, color, True), checked)

def has_legal_move(board, color, checked=None):
    opp = 'b' if color == 'r' else 'r'
    try:
        kp = board.index('K' if color == 'r' else 'k')
    except ValueError:
        return False
    if checked is None:
        checked = is_attacked(board, kp, opp)
    far = FAR_FROM_KING[kp]
    off = OFF_LINE[kp]
    attacked = is_attacked
    for frm, to in pseudo_moves(board, color):
        captured = board[to]
        if captured is not None and captured in 'Kk':
            continue
        if not checked and frm != kp and far[frm] and off[to]:
            return True
        board[to] = board[frm]; board[frm] = None
        nkp = to if frm == kp else kp
        ok = not attacked(board, nkp, opp)
        board[frm] = board[to]; board[to] = captured
        if ok:
            return True
    return False

def in_check(board, color):
    try:
        kp = board.index('K' if color == 'r' else 'k')
    except ValueError:
        return False
    return is_attacked(board, kp, 'b' if color == 'r' else 'r')

# ---------- 评估（红方视角，正分红优；公式与 v5.4 逐项一致，仅提速） ----------
def evaluate(board):
    pieces = [(i, p) for i, p in enumerate(board) if p is not None]
    # 单趟统计（标量替代 dict）：压宫 press、仕象、攻击者、大子、炮照应、帅位，
    # 并同趟建攻击图（语义同 is_attacked：车/飞将第一子、炮隔子、马蹩腿、
    # 兵进/横；不含仕象攻击），供悬子惩罚用。
    press_r = press_b = 0       # press_r = 黑子压入红九宫区的子数，反之亦然
    guards_r = guards_b = 0
    advisors_r = advisors_b = 0
    attackers_r = attackers_b = 0
    big_r = big_b = 0
    support_r = support_b = False  # 己方车马是否已进对方半场（炮照应）
    king_r = king_b = -1
    att_r = bytearray(90)
    att_b = bytearray(90)
    rays = RAYS
    knight_dest = KNIGHT_DEST
    sq_xy = SQ_XY
    for i, p in pieces:
        x, y = sq_xy[i]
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
            for ray in rays[i]:
                for to in ray:
                    att[to] = 1
                    if board[to] is not None:
                        break
        elif p in 'Cc':
            for ray in rays[i]:
                screen = False
                for to in ray:
                    if board[to] is not None:
                        if screen:
                            att[to] = 1
                            break
                        screen = True
        elif p in 'Nn':
            for to, leg in knight_dest[i]:
                if board[leg] is None:
                    att[to] = 1
        elif p in 'Pp':
            for to in (PAWN_DEST_R[i] if p == 'P' else PAWN_DEST_B[i]):
                att[to] = 1
    # 九宫实际威胁 = press + 中路车/炮直瞄（帅在五路时）
    threat_r, threat_b = press_r, press_b
    if king_r >= 0 and sq_xy[king_r][0] == 4:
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
    if king_b >= 0 and sq_xy[king_b][0] == 4:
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
    score = 0
    base_tab, c_pen, r_corner = _BASE, _C_PEN, _R_CORNER
    b_early, b_block = _B_EARLY, _B_BLOCK
    a_bonus, a_early, k_home, k_adv = _A_BONUS, _A_EARLY, _K_HOME, _K_ADV
    for i, p in pieces:
        v = base_tab[p][i]
        if p in 'RNBAKCP':
            threat, support = threat_r, support_r
            if p == 'N':
                x, y = sq_xy[i]
                mob = 0
                for to, leg in knight_dest[i]:
                    if board[leg] is None:
                        q = board[to]
                        if q is None or q in 'rnbakcp':
                            mob += 1
                v += mob * 9 if 'mob' not in _AB else 0
                if 'knightbonus' not in _AB:
                    if y == 9:
                        v -= 80 if opening else 35
                    elif opening:
                        v += 70
            elif p == 'C':
                pen = c_pen[p][i]
                if pen and not support:
                    v -= pen
            elif p == 'R':
                mob = 0
                for ray in rays[i]:
                    for to in ray:
                        mob += 1
                        if board[to] is not None:
                            break
                v += mob * 5 if 'mob' not in _AB else 0
                if opening:
                    v += -30 if r_corner[p][i] else 30
            elif p == 'B':
                # v5.8 仕象早动管束（棋理Q1：仕象原位是围墙，无威胁别乱动；飞象中路豁免）
                if total_big >= 8 and threat == 0 and b_early[p][i]:
                    v -= 60
                corner = b_block[p][i]
                if corner >= 0 and board[corner] == 'R':
                    v -= 65
            elif p == 'A':
                if threat >= 1:
                    v += a_bonus[p][i]
                elif total_big >= 8 and a_early[p][i]:
                    v -= 80  # v5.8 无威胁早动仕罚（防帅病转移到仕象，第七轮仕漏135cp）
            elif p == 'K':
                if sq_xy[i][0] == 4 and threat >= 1:
                    v -= 100 if threat == 1 else 200
                # v5.8 移植第七轮验证有效的帅步项：中局帅离位重罚，残局帅参战
                if total_big >= 7 and not k_home[p][i]:
                    v -= 280
                elif total_big <= 4 and threat == 0:
                    v += k_adv[p][i]
            score += v
        else:
            threat, support = threat_b, support_b
            if p == 'n':
                x, y = sq_xy[i]
                mob = 0
                for to, leg in knight_dest[i]:
                    if board[leg] is None:
                        q = board[to]
                        if q is None or q in 'RNBAKCP':
                            mob += 1
                v += mob * 9 if 'mob' not in _AB else 0
                if 'knightbonus' not in _AB:
                    if y == 0:
                        v -= 80 if opening else 35
                    elif opening:
                        v += 70
            elif p == 'c':
                pen = c_pen[p][i]
                if pen and not support:
                    v -= pen
            elif p == 'r':
                mob = 0
                for ray in rays[i]:
                    for to in ray:
                        mob += 1
                        if board[to] is not None:
                            break
                v += mob * 5 if 'mob' not in _AB else 0
                if opening:
                    v += -30 if r_corner[p][i] else 30
            elif p == 'b':
                if total_big >= 8 and threat == 0 and b_early[p][i]:
                    v -= 60
                corner = b_block[p][i]
                if corner >= 0 and board[corner] == 'r':
                    v -= 65
            elif p == 'a':
                if threat >= 1:
                    v += a_bonus[p][i]
                elif total_big >= 8 and a_early[p][i]:
                    v -= 80
            elif p == 'k':
                if sq_xy[i][0] == 4 and threat >= 1:
                    v -= 100 if threat == 1 else 200
                if total_big >= 7 and not k_home[p][i]:
                    v -= 280
                elif total_big <= 4 and threat == 0:
                    v += k_adv[p][i]
            score -= v
    # 牵制：己子挡在帅与对方车之间，或作为对方炮的唯一炮架
    for kp, sign, own_big, opp_rc in ((king_r, 1, 'RNC', 'rc'),
                                      (king_b, -1, 'rnc', 'RC')):
        if kp < 0 or 'pin' in _AB:
            continue
        for ray in rays[kp]:
            first = None
            for to in ray:
                q = board[to]
                if q is not None:
                    if first is None:
                        first = q
                    else:
                        if q in opp_rc and first in own_big:
                            score -= sign * (90 if q in 'Rr' else 60)
                        break
    # 悬子惩罚（攻击图已在首趟算清）
    hang_pen = _HANG_PEN
    if 'hang' not in _AB:
        for i, p in pieces:
            if p in 'RNC':
                if att_b[i] and not att_r[i]:
                    score -= hang_pen[p]
                    # v5.15 ④吃子回扣：悬子且对方正压宫（有即时反击），再罚
                    if 'caprebate' in _NEW and threat_r >= 1:
                        score -= _CAPREBATE[p]
            elif p in 'rnc':
                if att_r[i] and not att_b[i]:
                    score += hang_pen[p]
                    if 'caprebate' in _NEW and threat_b >= 1:
                        score += _CAPREBATE[p]
    # v5.15 ③马/象位置项：中盘（大子>=8）己方九宫无威胁时，
    # 马深入敌半无根、象踞边位各罚（第十五轮：不归点马6象3）
    if 'deepknight' in _NEW and total_big >= 8:
        for i, p in pieces:
            if p == 'N':
                if threat_r == 0 and sq_xy[i][1] <= 3 and not att_r[i]:
                    score -= 55
            elif p == 'n':
                if threat_b == 0 and sq_xy[i][1] >= 6 and not att_b[i]:
                    score += 55
            elif p == 'B':
                if threat_r == 0 and sq_xy[i][0] in (0, 8):
                    score -= 40
            elif p == 'b':
                if threat_b == 0 and sq_xy[i][0] in (0, 8):
                    score += 40
    # 组合进攻
    if 'combo' not in _AB:
        if attackers_r >= 2:
            score += (attackers_r - 1) * 70
        if attackers_b >= 2:
            score -= (attackers_b - 1) * 70
    # 九宫安全
    for g, adv_cnt, pr, kp, sign, king_dest, threat in (
            (guards_r, advisors_r, press_r, king_r, 1, KING_DEST_R, threat_r),
            (guards_b, advisors_b, press_b, king_b, -1, KING_DEST_B, threat_b)):
        missing = 4 - g
        pass  # v5.14 九宫去泡沫删项
        pass  # v5.14 九宫去泡沫删项
        if kp >= 0:
            if sq_xy[kp][0] == 4 and total_big <= 6 and threat >= 1:
                score -= sign * 170
            escapes = 0
            for to in king_dest[kp]:
                if board[to] is None:
                    escapes += 1
            score += sign * escapes * 20
    if 'advamp' not in _AB:
        if score > 300:
            score += attackers_r * 15
        elif score < -300:
            score -= attackers_b * 15
    return score

def order_moves(board, moves, color):
    valp = VALP
    def key(m):
        frm, to = m
        cap = board[to]
        s = 0
        if cap is not None:
            s = 10 * valp[cap] - valp[board[frm]] // 10
            # 贪吃惩罚：吃小子且深入对方半场、己方九宫被压时降序（评估层再扣）
            if valp[cap] <= 60 and board[frm] in 'RCrc':
                s -= 150
            # 贪吃扩到吃仕象：车炮冲对方底线区吃仕象降序，吃完九宫空虚被反杀的老剧本
            if cap in 'ABab' and board[frm] in 'RCrc':
                ty = SQ_Y[to]
                deep = (color == 'r' and ty <= 2) or (color == 'b' and ty >= 7)
                if deep:
                    s -= 260
        return -s
    return sorted(moves, key=key)

class Engine:
    """v5.6 搜索：v5.4 的置换表/杀手/历史/将军延伸/LMR/NMP/PVS/qsearch
    SEE 近似全部保留；提速靠预置表+Zobrist键+TT先探+qsearch只生成吃子。
    默认 depth=6、time_limit=8.0（v5.17 口径：根复核升格后总时限
    6s→8s，主搜索占 50%，其余留根选着 A/B 两阶段；v5.18 起 A/C/B
    三阶段切分 68/80/100；防重复罚400）。"""
    def __init__(self, depth=6, time_limit=8.0, use_book=True,
                 tt_mode='flat', mate_scan=True):
        self.depth = depth
        self.time_limit = time_limit
        self.use_book = use_book
        self.nodes = 0
        self.tt = {}
        self.tt_mode = tt_mode
        self.mate_scan = mate_scan
        self._root_scores = []
        # v5.15 ⑤定长 TT（设计 v515-tt-design）：扁平数组，内存写死约 8.9MB
        self.TT_SIZE = 1 << 19
        if tt_mode == 'flat':
            n = self.TT_SIZE
            self.tt_keys = _array('Q', bytes(8 * n))
            self.tt_scores = _array('i', bytes(4 * n))
            self.tt_moves = _array('h', bytes(2 * n))
            self.tt_depths = bytearray(n)
            self.tt_flags = bytearray(n)
            self.tt_occ = bytearray(n)
            self.tt_count = 0
        self.killers = {}
        self.history = {}
        self.deadline = None
        self.last_stats = {}

    def _tt_probe(self, h):
        if self.tt_mode == 'flat':
            idx = h & (self.TT_SIZE - 1)
            if self.tt_occ[idx] and self.tt_keys[idx] == h:
                bm = self.tt_moves[idx]
                return (self.tt_depths[idx], self.tt_scores[idx],
                        self.tt_flags[idx], (bm // 90, bm % 90))
            return None
        return self.tt.get(h)

    def _tt_store(self, h, depth, val, flag, bestm):
        if self.tt_mode == 'flat':
            idx = h & (self.TT_SIZE - 1)
            if not self.tt_occ[idx]:
                self.tt_occ[idx] = 1
                self.tt_count += 1
            elif self.tt_keys[idx] != h and self.tt_depths[idx] > depth:
                return  # 深度优先替换：浅层不挤掉深层异键条目
            self.tt_keys[idx] = h
            self.tt_scores[idx] = val
            self.tt_depths[idx] = depth
            self.tt_flags[idx] = flag
            self.tt_moves[idx] = bestm[0] * 90 + bestm[1]
            return
        if len(self.tt) < 400000:
            self.tt[h] = (depth, val, flag, bestm)

    def _mate_threat(self, board, color):
        """v5.15 ②根节点杀棋扫描：我方刚走完、轮到对方走时，
        对方将军着的最危险档：2=有将军着令我方无应着（下步被绝杀）；
        1=有将军着令我方仅 1 个应着；0=无此威胁。"""
        opp = 'b' if color == 'r' else 'r'
        worst = 0
        for frm, to in legal_moves(board, opp):
            piece = board[frm]
            cap = board[to]
            board[to] = piece; board[frm] = None
            try:
                if in_check(board, color):
                    n = len(legal_moves(board, color, True))
                    if n == 0:
                        return 2
                    if n == 1:
                        worst = 1
            finally:
                board[frm] = piece; board[to] = cap
        return worst

    def _mate_threat2(self, board, color, deadline=None):
        """v5.18 mate_scan 纵深 2 层：board 为我方刚走完、轮到对方走的
        局面。对方有 2 层内必杀返回 True：存在对方着法 o1（将军着或
        静步），使我方一切合法应着 r 之后对方都有一手绝杀
        （_mate_threat==2）；o1 本身令我方无合法着（绝杀/困毙）亦算。
        对方无合法着（我方候选已先成杀/困毙对方）返回 False。
        deadline 到点抛 TimeoutError——调用方据此停扫，未扫候选按
        未否决处理；已返回 True 的否决是完整证明，不受影响。
        顺序优化只为早停：o1 将军着优先、应着按引擎排序（吃攻击子/
        杀手着在前），任一应着能避杀即证 o1 非必杀，立刻换下一 o1。"""
        opp = 'b' if color == 'r' else 'r'
        opp_moves = legal_moves(board, opp)
        if not opp_moves:
            return False
        ordered = self._order(board, opp_moves, opp, 0)
        checks, quiet = [], []
        for m in ordered:
            piece = board[m[0]]; cap = board[m[1]]
            board[m[1]] = piece; board[m[0]] = None
            (checks if in_check(board, color) else quiet).append(m)
            board[m[0]] = piece; board[m[1]] = cap
        for frm, to in checks + quiet:
            if deadline is not None and _time() > deadline:
                raise TimeoutError
            piece = board[frm]; cap = board[to]
            board[to] = piece; board[frm] = None
            try:
                replies = legal_moves(board, color)
                if not replies:
                    return True
                forced = True
                for r in self._order(board, replies, color, 0):
                    if deadline is not None and _time() > deadline:
                        raise TimeoutError
                    rp = board[r[0]]; rcap = board[r[1]]
                    board[r[1]] = rp; board[r[0]] = None
                    try:
                        if self._mate_threat(board, color) != 2:
                            forced = False
                            break
                    finally:
                        board[r[0]] = rp; board[r[1]] = rcap
                if forced:
                    return True
            finally:
                board[frm] = piece; board[to] = cap
        return False

    def _mate2_of(self, board, color, cand, deadline):
        """对根候选 cand 走完后的局面做 2 层必杀扫描（走子自恢复）。"""
        m = cand['move']
        piece = board[m[0]]; cap = board[m[1]]
        board[m[1]] = piece; board[m[0]] = None
        try:
            return self._mate_threat2(board, color, deadline)
        finally:
            board[m[0]] = piece; board[m[1]] = cap

    def _root_move_value(self, board, color, m, depth, h0, big_r, big_b,
                         seen):
        """根候选复核：全窗 (-INF, INF) 按根迭代同口径重搜一手取精确分
        （含防重复罚400）。根迭代用的是 scout 窗 (-INF, -alpha)，
        非最优候选的根评分只是上界，同分平台里真假难辨——复核把
        并列候选的分都打实。调用方负责 deadline 兜底。"""
        opp = 'b' if color == 'r' else 'r'
        frm, to = m
        piece = board[frm]
        cap = board[to]
        board[to] = piece; board[frm] = None
        nh = h0 ^ ZOBRIST_SIDE ^ ZOBRIST[piece][frm] ^ ZOBRIST[piece][to]
        nbr, nbb = big_r, big_b
        if cap is not None:
            nh ^= ZOBRIST[cap][to]
            if cap in 'RNCrnc':
                if cap in 'RNBAKCP':
                    nbr -= 1
                else:
                    nbb -= 1
        try:
            val = -self.search(board, opp, depth - 1, -INF, INF, 1,
                               nh, nbr, nbb)
            if seen and val > -50 and to_fen(board, opp) in seen:
                val -= 400
        finally:
            board[frm] = piece; board[to] = cap
        return val

    def _root_select(self, board, color, h0, big_r, big_b, seen, completed,
                     t_start):
        """v5.20 根选着层 = v5.18 全部机制 + v5.19 三项改动修三处错
        （第二十六轮：v5.19 净回退，执黑坏手 3→5——截断封顶方向
        反了人为制造假同分带、salvage 确认集比回退可选集小、
        +3 门槛 100 定高）：
        1) 大平台截断保留 v5.19 形式（scout 同分带 >6 时 A 只打实
           前 6 人、A 截止提前 0.55T、B 保底 salvage），但未打实者
           分数封顶改到带底之下：cap = min(已打实最低分 - 1,
           已打实最高分 - 11)，保证不进同分带竞争、更不进 B 阶段
           group，只保留在池内作 C 阶段扩展扫描与回退的兜底资格。
           group 判定因此回到打实分口径（v5.19 里 #13 的假 grp=7
           应回到 grp=1 独走工况）。
        2) salvage 可选集不得小于回退可选集：salvage 确认分并入
           分数后，先按 v5.19 规则在确认集内选 pick_conf，再算
           全池（alive 全域、确认者用确认分、未确认者用现行分）
           的 threat 保守序首选 fb；fb 与 pick_conf 不同且 threat
           不高于、分数不低于 pick_conf 时改选 fb（stats
           root_salvage_fb=1）——确认集"选不出"时全池回退随时可
           用，不许只在确认集里选（v5.19 #38 教训：确认集把
           best20 关在门外、坏手以确认分在集内胜出）。
        3) 门槛按实测重定：独走 +2 压分 >60 即触发首选 +3
           （v5.19 是 >100，#7 实测压分 85/65 两种口径都够不着）；
           次名补确认门槛 >150 降到 >100（#11 实测压分 126）。
        其余口径与 v5.18/v5.19 不变：mate_scan threat=2 硬否决、
        threat=1 同分带次级键；候选池 top-12；C 阶段 2 层必杀
        扫描否决（A 后 B 前，截止 0.80T）；B 阶段带内一律 +1、
        独走 +2（+3/次名补确认见上）；A/B 阶段分数原子性（子步
        逐个原子）；回退 threat 保守序全池。
        预算切分（总时限 T）：主搜索 50%；A 截止 0.68T（截断时
        0.55T）；C 截止 0.80T；B（含 salvage）截止 T（硬顶）。
        返回 (bestm, best_score, stats)。"""
        T = self.time_limit
        dl_a = (t_start + T * 0.68) if T else None
        dl_c = (t_start + T * 0.80) if T else None
        dl_b = (t_start + T) if T else None
        cands = sorted(self._root_scores, key=lambda x: -x[0])[:12]
        info = []
        for i, (val, m) in enumerate(cands):
            piece = board[m[0]]
            cap = board[m[1]]
            board[m[1]] = piece; board[m[0]] = None
            try:
                w = self._mate_threat(board, color)
            finally:
                board[m[0]] = piece; board[m[1]] = cap
            info.append({'move': m, 'score': val, 'threat': w, 'ord': i,
                         'exact': None, 'deep': None, 'mate2': None})
        all_threat2 = all(c['threat'] >= 2 for c in info)
        pool = [c for c in info if c['threat'] < 2] or info
        n_exact = n_deep = 0
        a_aborted = b_aborted = 0
        group_n = 0
        solo2 = solo3 = run2 = 0
        solo_drop = 0
        a_trunc = 0
        salvage_n = 0
        salvage_fb = 0
        pick_path = 'band'
        finalists = None
        saved_deadline = self.deadline
        # ---- A 阶段：池内打实（大平台截断，未打实者封顶带底之下） ----
        if completed >= 1:
            top_scout = max(c['score'] for c in pool)
            band_scout = [c for c in pool if c['score'] >= top_scout - 10]
            if len(band_scout) > 6:
                a_targets = sorted(
                    band_scout,
                    key=lambda c: (-c['score'], c['threat'], c['ord']))[:6]
                dl_a_eff = (t_start + T * 0.55) if T else None
                a_trunc = 1
            else:
                a_targets = list(pool)
                dl_a_eff = dl_a
            a_ids = {id(c) for c in a_targets}
            self.deadline = dl_a_eff
            try:
                vals = {}
                for c in a_targets:
                    vals[id(c)] = self._root_move_value(
                        board, color, c['move'], completed, h0, big_r,
                        big_b, seen)
                for c in a_targets:
                    c['exact'] = vals[id(c)]
                    c['score'] = vals[id(c)]
                n_exact = len(a_targets)
                if a_trunc:
                    ex = list(vals.values())
                    cap = min(min(ex) - 1, max(ex) - 11)
                    for c in pool:
                        if id(c) not in a_ids and c['score'] > cap:
                            c['score'] = cap
            except TimeoutError:
                a_aborted = 1
                for c in pool:
                    c['exact'] = None
            finally:
                self.deadline = saved_deadline
        # ---- C 阶段：mate_scan 纵深 2 层，同分带硬否决 ----
        n_scan2 = n_veto2 = 0
        c_aborted = 0
        veto = set()
        if not all_threat2:
            best0 = max(c['score'] for c in pool)
            band0 = [c for c in pool if c['score'] >= best0 - 10]
            band0.sort(key=lambda c: (-c['score'], c['ord']))
            band_ids = {id(c) for c in band0}
            rest = sorted((c for c in pool if id(c) not in band_ids),
                          key=lambda c: (-c['score'], c['ord']))
            try:
                for c in band0:
                    v = self._mate2_of(board, color, c, dl_c)
                    c['mate2'] = v
                    n_scan2 += 1
                    if v:
                        veto.add(id(c))
                        n_veto2 += 1
                if veto and len(veto) == len(band0):
                    # 整带皆必杀：向池内按分数序扩展，找第一个幸存者
                    for c in rest:
                        v = self._mate2_of(board, color, c, dl_c)
                        c['mate2'] = v
                        n_scan2 += 1
                        if v:
                            veto.add(id(c))
                            n_veto2 += 1
                        else:
                            break
            except TimeoutError:
                c_aborted = 1
        alive = [c for c in pool if id(c) not in veto] or pool
        if completed >= 1 and a_aborted:
            # ---- B 保底 salvage：A 作废后按 threat 保守序逐个 +1
            # 确认前 3 人（逐个原子），确认分并入分数；最终选择
            # 不局限于确认集（见 docstring 2) 与文末修正 2） ----
            self.deadline = dl_b
            got = {}
            try:
                salv = sorted(alive, key=lambda c: (c['threat'],
                                                    -c['score'],
                                                    c['ord']))[:3]
                for c in salv:
                    got[id(c)] = self._root_move_value(
                        board, color, c['move'], completed + 1, h0,
                        big_r, big_b, seen)
            except TimeoutError:
                pass
            finally:
                self.deadline = saved_deadline
            if got:
                salvage_n = len(got)
                for c in alive:
                    if id(c) in got:
                        c['deep'] = got[id(c)]
                        c['score'] = got[id(c)]
                n_deep = len(got)
                finalists = [c for c in alive if id(c) in got]
                pick_path = 'salvage'
            else:
                b_aborted = 1
        elif completed >= 1:
            # ---- B 阶段：幸存同分带复核（独走 +2/+3/次名，其余 +1） ----
            top = max(c['score'] for c in alive)
            group = [c for c in alive if c['score'] >= top - 10]
            group_n = len(group)
            self.deadline = dl_b
            try:
                if len(group) == 1:
                    solo2 = 1
                    lead = group[0]
                    pre = lead['score']
                    v2 = self._root_move_value(
                        board, color, lead['move'], completed + 2, h0,
                        big_r, big_b, seen)
                    lead['deep'] = v2
                    lead['score'] = v2
                    n_deep += 1
                    solo_drop = pre - v2
                    # 自适应深确认：+2 后仍居首且压分 >60 → +3
                    if v2 >= max(c['score'] for c in alive) \
                            and solo_drop > 60:
                        try:
                            v3 = self._root_move_value(
                                board, color, lead['move'],
                                completed + 3, h0, big_r, big_b, seen)
                            lead['deep'] = v3
                            lead['score'] = v3
                            n_deep += 1
                            solo3 = 1
                            solo_drop = pre - v3
                        except TimeoutError:
                            pass  # 保留 +2 分
                    # 次名补确认：压分 >100 → 次名 +2 后重排
                    if solo_drop > 100:
                        others = [c for c in alive if c is not lead]
                        if others:
                            ru = max(others, key=lambda c: c['score'])
                            try:
                                vr = self._root_move_value(
                                    board, color, ru['move'],
                                    completed + 2, h0, big_r, big_b,
                                    seen)
                                ru['deep'] = vr
                                ru['score'] = vr
                                n_deep += 1
                                run2 = 1
                            except TimeoutError:
                                pass  # 只丢弃补确认本身
                else:
                    vals = {}
                    for c in group:
                        vals[id(c)] = self._root_move_value(
                            board, color, c['move'], completed + 1, h0,
                            big_r, big_b, seen)
                    leader = max(alive,
                                 key=lambda c: vals.get(id(c),
                                                        c['score']))
                    if id(leader) not in vals:
                        vals[id(leader)] = self._root_move_value(
                            board, color, leader['move'], completed + 1,
                            h0, big_r, big_b, seen)
                    for c in alive:
                        if id(c) in vals:
                            c['deep'] = vals[id(c)]
                            c['score'] = vals[id(c)]
                    n_deep = len(vals)
            except TimeoutError:
                b_aborted = 1
            finally:
                self.deadline = saved_deadline
        if finalists is not None:
            best_score = max(c['score'] for c in finalists)
            band = [c for c in finalists
                    if c['score'] >= best_score - 10]
            pick = min(band, key=lambda c: (c['threat'], -c['score'],
                                            c['ord']))
            # 修正 2：全池 threat 保守序首选（确认分已并入）若不劣于
            # 确认集首选（threat 不高、分数不低），改选全池首选
            fb = min(alive, key=lambda c: (c['threat'], -c['score'],
                                           c['ord']))
            if fb is not pick and fb['threat'] <= pick['threat'] \
                    and fb['score'] >= pick['score']:
                pick = fb
                salvage_fb = 1
                band = [pick]
        elif n_exact == 0 and n_deep == 0 and (a_aborted or b_aborted):
            # 回退保守排序：threat 最低优先于分数，可选池全域
            pick_path = 'fallback'
            pick = min(alive, key=lambda c: (c['threat'], -c['score'],
                                             c['ord']))
            band = [pick]
        else:
            best_score = max(c['score'] for c in alive)
            band = [c for c in alive if c['score'] >= best_score - 10]
            pick = min(band, key=lambda c: (c['threat'], -c['score'],
                                            c['ord']))
        stats = {'mate_scan_worst': pick['threat'],
                 'root_pool': len(pool),
                 'root_tie_group': group_n,
                 'root_rechecked': n_exact,
                 'root_deepened': n_deep,
                 'root_solo_deep2': solo2,
                 'root_solo_deep3': solo3,
                 'root_solo_drop': solo_drop,
                 'root_runnerup_deep2': run2,
                 'root_a_truncated': a_trunc,
                 'root_salvage': salvage_n,
                 'root_salvage_fb': salvage_fb,
                 'root_pick_path': pick_path,
                 'root_exact_aborted': a_aborted,
                 'root_deep_aborted': b_aborted,
                 'root_recheck_aborted': 1 if (a_aborted or b_aborted)
                 else 0,
                 'mate_scan2_checked': n_scan2,
                 'mate_scan2_vetoed': n_veto2,
                 'mate_scan2_aborted': c_aborted,
                 'root_band': len(band)}
        return pick['move'], pick['score'], stats

    def _order(self, board, moves, color, ply, tt_move=None):
        killers = self.killers.get(ply, ())
        valp = VALP
        history_get = self.history.get
        scored = []
        append = scored.append
        for frm, to in moves:
            cap = board[to]
            if (frm, to) == tt_move:
                sc = 10 ** 7
            elif cap is not None:
                sc = 100000 + 10 * valp[cap] - valp[board[frm]] // 10
                if valp[cap] <= 60 and board[frm] in 'RCrc':
                    sc -= 150
                if cap in 'ABab' and board[frm] in 'RCrc':
                    ty = SQ_Y[to]
                    if (color == 'r' and ty <= 2) or (color == 'b' and ty >= 7):
                        sc -= 260
            elif (frm, to) in killers:
                sc = 90000
            else:
                sc = history_get((color, frm, to), 0)
            append((-sc, frm, to))
        scored.sort()
        return [(frm, to) for _, frm, to in scored]

    def search(self, board, color, depth, alpha, beta, ply, h, big_r, big_b):
        self.nodes += 1
        if self.deadline is not None and (self.nodes & 2047) == 0 \
                and _time() > self.deadline:
            raise TimeoutError
        opp = 'b' if color == 'r' else 'r'
        checked = in_check(board, color)
        if depth == 0 and ply > 0:
            if checked:
                depth = 1  # 将军延伸
            else:
                if not has_legal_move(board, color, checked):
                    return -100000 + ply
                return self.qsearch(board, color, alpha, beta, ply, checked)
        alpha0 = alpha
        tt_move = None
        if ply > 0:
            ent = self._tt_probe(h)
            if ent is not None:
                ed, ev, eflag, tt_move = ent
                if ed >= depth:
                    if eflag == 0:
                        return ev
                    if eflag == 1 and ev >= beta:
                        return ev
                    if eflag == 2 and ev <= alpha:
                        return ev
        # 空着裁剪（同 v5.4 条件）
        if depth >= 3 and ply > 0 and beta < 90000 and not checked:
            big = big_r if color == 'r' else big_b
            if big >= 3:
                static = evaluate(board) * (1 if color == 'r' else -1)
                if static >= beta:
                    val = -self.search(board, opp, depth - 3, -beta, -beta + 1,
                                       ply + 1, h ^ ZOBRIST_SIDE, big_r, big_b)
                    if val >= beta:
                        return beta
        moves = legal_moves(board, color, checked)
        if not moves:
            return -100000 + ply
        best, bestm = -INF, moves[0]
        for i, (frm, to) in enumerate(self._order(board, moves, color, ply, tt_move)):
            piece = board[frm]
            cap = board[to]
            board[to] = piece; board[frm] = None
            nh = h ^ ZOBRIST_SIDE ^ ZOBRIST[piece][frm] ^ ZOBRIST[piece][to]
            nbr, nbb = big_r, big_b
            if cap is not None:
                nh ^= ZOBRIST[cap][to]
                if cap in 'RNCrnc':
                    if cap in 'RNBAKCP':
                        nbr -= 1
                    else:
                        nbb -= 1
            try:
                if i == 0:
                    val = -self.search(board, opp, depth - 1, -beta, -alpha,
                                       ply + 1, nh, nbr, nbb)
                else:
                    if i >= 6 and depth >= 3 and cap is None and ply > 0:
                        val = -self.search(board, opp, depth - 2, -alpha - 1, -alpha,
                                           ply + 1, nh, nbr, nbb)
                    else:
                        val = -self.search(board, opp, depth - 1, -alpha - 1, -alpha,
                                           ply + 1, nh, nbr, nbb)
                    if alpha < val < beta:
                        val = -self.search(board, opp, depth - 1, -beta, -alpha,
                                           ply + 1, nh, nbr, nbb)
            finally:
                board[frm] = piece; board[to] = cap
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
        self._tt_store(h, depth, best, flag, bestm)
        return best

    def qsearch(self, board, color, alpha, beta, ply, checked=None):
        self.nodes += 1
        if self.deadline is not None and (self.nodes & 2047) == 0 \
                and _time() > self.deadline:
            raise TimeoutError
        opp = 'b' if color == 'r' else 'r'
        if checked is None:
            checked = in_check(board, color)
        if checked:
            # v5.13: 被将军禁止 stand-pat，必须搜全部应将着；
            # 无应着 = 绝杀/困毙。旧版此处 stand-pat + 只看吃子，
            # 叶节点对绝杀威胁全盲（Q13 大漏手一手到 mate 分的主因之一）。
            evasions = legal_moves(board, color, True)
            if not evasions:
                return -100000 + ply
            if ply > 24:
                return evaluate(board) * (1 if color == 'r' else -1)
            for frm, to in self._order(board, evasions, color, ply):
                piece = board[frm]
                cap = board[to]
                board[to] = piece; board[frm] = None
                try:
                    val = -self.qsearch(board, opp, -beta, -alpha, ply + 1)
                finally:
                    board[frm] = piece; board[to] = cap
                if val >= beta:
                    return beta
                if val > alpha:
                    alpha = val
            return alpha
        stand = evaluate(board) * (1 if color == 'r' else -1)
        if stand >= beta:
            return beta
        if stand > alpha:
            alpha = stand
        if ply > 24:
            return alpha
        caps = legal_captures(board, color, checked)
        for frm, to in self._order(board, caps, color, ply):
            cap = board[to]
            if stand + VALP[cap] + 200 < alpha:
                continue
            if VALP[board[frm]] > VALP[cap] + 150 \
                    and is_attacked(board, to, opp) and not is_attacked(board, to, color):
                continue
            piece = board[frm]
            board[to] = piece; board[frm] = None
            try:
                val = -self.qsearch(board, opp, -beta, -alpha, ply + 1)
            finally:
                board[frm] = piece; board[to] = cap
            if val >= beta:
                return beta
            if val > alpha:
                alpha = val
        return alpha

    def best_move(self, board, color, seen=None):
        board = board[:]
        t_start = _time()
        self.nodes = 0
        if self.tt_mode == 'flat':
            self.tt_occ = bytearray(self.TT_SIZE)
            self.tt_count = 0
        else:
            self.tt.clear()
        self.killers.clear(); self.history.clear()
        moves = legal_moves(board, color)
        if not moves:
            self.last_stats = {'completed_depth': 0, 'book': False, 'nodes': 0,
                               'seconds': 0.0}
            return None, -100000
        # 开局库（仅红方；走进已出现局面则弃库走搜索）
        if self.use_book and color == 'r':
            bm = BOOK.get(to_fen(board, color))
            if bm is not None and bm in moves:
                cap = board[bm[1]]
                board[bm[1]] = board[bm[0]]; board[bm[0]] = None
                repeat = bool(seen) and to_fen(board, 'b') in seen
                board[bm[0]] = board[bm[1]]; board[bm[1]] = cap
                if not repeat:
                    self.last_stats = {'completed_depth': 0, 'book': True,
                                       'nodes': 0,
                                       'seconds': round(_time() - t_start, 3)}
                    return bm, evaluate(board)
        opp = 'b' if color == 'r' else 'r'
        ordered = self._order(board, moves, color, 0)
        bestm, best = ordered[0], -INF
        h0 = zobrist(board, color)
        big_r = sum(1 for p in board if p is not None and p in 'RNC')
        big_b = sum(1 for p in board if p is not None and p in 'rnc')
        completed = 0
        # v5.20 预算切分：mate_scan 开且有限时，主搜索只用总时限
        # 的 50%，其余留给 _root_select 的 A（全窗打实，截止 68%；
        # 大平台截断时只打实 6 人、截止提前到 55%）、C（2 层杀棋
        # 扫描，截止 80%）与 B（复核升格/保底 salvage，截止 100%
        # 硬顶）三阶段。复核升格后成本大涨，主搜索吃满会把后续阶段一起
        # 饿死（第二十轮 #44 故障的推广）。
        main_budget = self.time_limit
        if self.time_limit and self.mate_scan:
            main_budget = self.time_limit * 0.50
        self.deadline = t_start + main_budget if self.time_limit else None
        try:
            for d in range(1, self.depth + 1):
                iter_t0 = _time()
                alpha, cur_best, cur_m = -INF, -INF, ordered[0]
                scores = []
                for frm, to in ordered:
                    piece = board[frm]
                    cap = board[to]
                    board[to] = piece; board[frm] = None
                    nh = h0 ^ ZOBRIST_SIDE ^ ZOBRIST[piece][frm] ^ ZOBRIST[piece][to]
                    nbr, nbb = big_r, big_b
                    if cap is not None:
                        nh ^= ZOBRIST[cap][to]
                        if cap in 'RNCrnc':
                            if cap in 'RNBAKCP':
                                nbr -= 1
                            else:
                                nbb -= 1
                    try:
                        val = -self.search(board, opp, d - 1, -INF, -alpha, 1,
                                           nh, nbr, nbb)
                        # 防重复：v5.4 口径罚400（v5.5 的600已回退）
                        if seen and val > -50 and to_fen(board, opp) in seen:
                            val -= 400
                    finally:
                        board[frm] = piece; board[to] = cap
                    scores.append((val, (frm, to)))
                    if val > cur_best:
                        cur_best, cur_m = val, (frm, to)
                    if cur_best > alpha:
                        alpha = cur_best
                bestm, best = cur_m, cur_best
                completed = d
                self._root_scores = list(scores)
                ordered = [m for _, m in sorted(scores, key=lambda x: -x[0])]
                if self.deadline:
                    now = _time()
                    if now > self.deadline:
                        break
                    # 软停：下一层预计耗时（本层x2）超主搜索预算则不再
                    # 开新层，省下注定超时丢弃的搜索时间（不改已完成层
                    # 结果）；预算口径与 deadline 一致（复核预留后 50%）
                    if d >= 3 and d < self.depth and \
                            (now - t_start) + (now - iter_t0) * 2.0 > main_budget:
                        break
        except TimeoutError:
            pass
        finally:
            self.deadline = None
        # v5.18 根选着层：mate_scan 改型（threat=2 硬否决、threat=1 只作
        # 同分带次级键）+ 候选池 top-12 全窗打实 + C 阶段 2 层必杀
        # 扫描否决 + 复核升格（带内一律 +1 深度、独走 +2 确认），
        # 统一在 _root_select 里选。
        # （v5.15 旧式 50000/350 罚分重选已废：第十九轮实测罚分锁死坏手。）
        scan_worst = None
        root_stats = {}
        if self.mate_scan and self._root_scores:
            bestm, best, root_stats = self._root_select(
                board, color, h0, big_r, big_b, seen, completed, t_start)
            scan_worst = root_stats['mate_scan_worst']
        self.last_stats = {'completed_depth': completed, 'book': False,
                           'nodes': self.nodes,
                           'tt_size': (len(self.tt) if self.tt_mode == 'dict'
                                       else self.tt_count),
                           'mate_scan_worst': scan_worst,
                           'seconds': round(_time() - t_start, 3)}
        self.last_stats.update(root_stats)
        return bestm, best

def sq_to_uci(sq):
    return chr(ord('a') + sq % 9) + str(9 - sq // 9)

def uci_to_sq(s):
    return (9 - int(s[1])) * 9 + (ord(s[0]) - ord('a'))

def move_to_uci(m):
    return sq_to_uci(m[0]) + sq_to_uci(m[1])

def uci_to_move(s):
    return (uci_to_sq(s[:2]), uci_to_sq(s[2:4]))


# ---------- v5.6 自建小开局库 ----------
# 通用开局思路自建线（中炮对屏风马/顺炮/列炮/飞象/士角炮/卒底炮/进卒/
# 补士/边马，兵三/兵七进一转中炮等），未复制他人代码或数据文件。
# 每条线为完整 UCI 着法序列（红黑交替），红方回合局面 -> 红方着法入书；
# 左右镜像线自动生成（炮八平五/兵七进一）。书外局面走搜索。
_BOOK_LINES = [
    # 中炮（炮二平五）对屏风马及换序
    "h2e2 h9g7 h0g2 b9c7 i0h0 c6c5 g3g4 i9h9 b0c2 g6g5 c3c4",
    "h2e2 h9g7 h0g2 b9c7 i0h0 g6g5 g3g4 c6c5 b0c2 a9b9 c3c4",
    "h2e2 b9c7 h0g2 h9g7 i0h0 c6c5 g3g4 i9h9 b0c2 g6g5 c3c4",
    "h2e2 h9g7 h0g2 i9h9 i0h0 c6c5 g3g4 b9c7 b0c2 g6g5 c3c4",
    "h2e2 h9g7 h0g2 c6c5 i0h0 b9c7 g3g4 i9h9 b0c2",
    "h2e2 h9g7 h0g2 g6g5 g3g4 b9c7 i0h0 c6c5 b0c2",
    # 中炮对顺炮/列炮（黑炮平中）
    "h2e2 h7e7 h0g2 b9c7 i0h0 h9g7 b0c2 c6c5 g3g4",
    "h2e2 h7e7 h0g2 h9g7 i0h0 b9c7 b0c2 g6g5 g3g4",
    "h2e2 b7e7 h0g2 h9g7 i0h0 b9c7 b0c2 c6c5 g3g4",
    "h2e2 b7e7 h0g2 b9c7 b0c2 h9g7 i0h0 g6g5 g3g4",
    # 中炮对飞象
    "h2e2 c9e7 h0g2 h9g7 i0h0 b9c7 g3g4 c6c5 b0c2",
    "h2e2 g9e7 h0g2 b9c7 b0c2 h9g7 i0h0 c6c5 g3g4",
    "h2e2 c9e7 h0g2 b9c7 b0c2 h9g7 i0h0 g6g5 g3g4",
    # 中炮对士角炮/卒底炮
    "h2e2 b7d7 h0g2 h9g7 i0h0 b9c7 g3g4 c6c5 b0c2",
    "h2e2 h7f7 h0g2 b9c7 b0c2 h9g7 i0h0 c6c5 g3g4",
    "h2e2 b7b6 h0g2 h9g7 i0h0 b9c7 g3g4 g6g5 b0c2",
    "h2e2 h7h6 h0g2 b9c7 b0c2 h9g7 i0h0 c6c5 g3g4",
    # 中炮对进卒/中卒/补士/边马/边车
    "h2e2 c6c5 h0g2 h9g7 i0h0 b9c7 g3g4 g6g5 b0c2",
    "h2e2 g6g5 g3g4 h9g7 h0g2 b9c7 i0h0 c6c5 b0c2",
    "h2e2 e6e5 h0g2 h9g7 i0h0 b9c7 g3g4 c6c5 b0c2",
    "h2e2 d9e8 h0g2 h9g7 i0h0 b9c7 g3g4 c6c5 b0c2",
    "h2e2 f9e8 h0g2 b9c7 b0c2 h9g7 i0h0 c6c5 g3g4",
    "h2e2 b9a7 h0g2 h9g7 i0h0 c6c5 g3g4 b7e7 b0c2",
    "h2e2 h9i7 h0g2 b9c7 b0c2 c6c5 g3g4 i9h9 i0h0",
    "h2e2 a9a8 h0g2 h9g7 i0h0 b9c7 g3g4 c6c5 b0c2",
    "h2e2 i9i8 h0g2 b9c7 b0c2 h9g7 i0h0 c6c5 g3g4",
    # 兵三进一：转中炮/出马
    "g3g4 g6g5 h2e2 h9g7 h0g2 b9c7 i0h0 c6c5 b0c2",
    "g3g4 c6c5 h2e2 h9g7 h0g2 b9c7 i0h0 g6g5 b0c2",
    "g3g4 h7e7 h0g2 b9c7 i0h0 h9g7 b0c2 c6c5 c3c4",
    "g3g4 b7e7 h0g2 h9g7 i0h0 b9c7 b0c2 g6g5 c3c4",
    "g3g4 h9g7 h2e2 b9c7 h0g2 c6c5 i0h0 g6g5 b0c2",
    "g3g4 b9c7 h2e2 h9g7 h0g2 g6g5 i0h0 c6c5 b0c2",
    "g3g4 c9e7 h2e2 h9g7 h0g2 b9c7 i0h0 c6c5 b0c2",
    "g3g4 e6e5 h2e2 h9g7 h0g2 b9c7 i0h0 c6c5 b0c2",
    "g3g4 d9e8 h2e2 h9g7 h0g2 b9c7 i0h0 c6c5 b0c2",
    # 炮八平五交叉应对（黑方不按镜像应招时）
    "b2e2 h9g7 b0c2 b9c7 a0b0 g6g5 c3c4 i9h9 h0g2",
    "b2e2 h7e7 b0c2 b9c7 a0b0 h9g7 h0g2 c6c5 c3c4",
    "b2e2 g6g5 c3c4 b9c7 b0c2 h9g7 a0b0 c6c5 h0g2",
]

def _mirror_uci(u):
    return ''.join(chr(ord('a') + 8 - (ord(u[i]) - ord('a'))) + u[i+1]
                   for i in (0, 2))


# depth16 验书后剔除的局面（书着漏分>=80cp，出书走搜索；见 book-vet.json）
_BOOK_EXCLUDE = {
    '1nbakab1r/r8/1c4nc1/p1p1p1p1p/9/9/P1P1P1P1P/1C2C1N2/9/RNBAKAB1R w',
    '1nbakabnr/r8/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C2C4/9/RNBAKABNR w',
    '1nbakabnr/r8/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/4C2C1/9/RNBAKABNR w',
    '1rbakab1r/9/1cn3nc1/p3p1p1p/2p6/6P2/P1P1P3P/1C2C1N2/9/RNBAKABR1 w',
    '1rbakab1r/9/1cn3nc1/p3p3p/2p3p2/2P6/P3P1P1P/2N1C1NC1/9/1RBAKAB1R w',
    '1rbakab1r/9/1cn3nc1/p3p3p/2p3p2/6P2/P1P1P3P/1CN1C1N2/9/R1BAKABR1 w',
    '2bakab1r/r8/1cn3nc1/p1p1p1p1p/9/9/P1P1P1P1P/1C2C1N2/9/RNBAKABR1 w',
    '2bakab1r/r8/1cn3nc1/p1p1p3p/6p2/9/P1P1P1P1P/2N1C1NC1/9/1RBAKAB1R w',
    '2bakab1r/r8/1cn3nc1/p3p1p1p/2p6/6P2/P1P1P3P/1C2C1N2/9/RNBAKABR1 w',
    'r1b1kab1r/4a4/1cn3nc1/p1p1p1p1p/9/9/P1P1P1P1P/1C2C1N2/9/RNBAKABR1 w',
    'r1b1kab1r/4a4/1cn3nc1/p1p1p3p/6p2/9/P1P1P1P1P/2N1C1NC1/9/1RBAKAB1R w',
    'r1b1kab1r/4a4/1cn3nc1/p3p1p1p/2p6/6P2/P1P1P3P/1C2C1N2/9/RNBAKABR1 w',
    'r1bak1b1r/4a4/1cn3nc1/p1p1p1p1p/9/9/P1P1P1P1P/2N1C2C1/9/1RBAKABNR w',
    'r1bak1b1r/4a4/1cn3nc1/p1p1p3p/6p2/2P6/P3P1P1P/2N1C2C1/9/1RBAKABNR w',
    'r1bak1b1r/4a4/1cn3nc1/p3p1p1p/2p6/9/P1P1P1P1P/1CN1C1N2/9/R1BAKABR1 w',
    'r1baka2r/9/1cn1b1nc1/p1p1p1p1p/9/9/P1P1P1P1P/2N1C2C1/9/1RBAKABNR w',
    'r1baka2r/9/1cn1b1nc1/p1p1p3p/6p2/2P6/P3P1P1P/2N1C2C1/9/1RBAKABNR w',
    'r1baka2r/9/1cn1b1nc1/p3p1p1p/2p6/9/P1P1P1P1P/1CN1C1N2/9/R1BAKABR1 w',
    'r1baka2r/9/1cn1b1nc1/p3p1p1p/2p6/9/P1P1P1P1P/2N1C1NC1/9/1RBAKAB1R w',
    'r1bakab1r/9/1cn1c1n2/p1p1p1p1p/9/2P6/P3P1P1P/1CN4C1/9/1RBAKABNR w',
    'r1bakab1r/9/1cn1c1n2/p1p1p3p/6p2/9/P1P1P1P1P/1CN1C1N2/9/R1BAKABR1 w',
    'r1bakab1r/9/1cn1c1n2/p3p1p1p/2p6/2P6/P3P1P1P/1CN3NC1/9/1RBAKAB1R w',
    'r1bakab1r/9/1cn1c1n2/p3p1p1p/2p6/6P2/P1P1P3P/1CN3NC1/9/R1BAKABR1 w',
    'r1bakab1r/9/1cn1c1n2/p3p1p1p/2p6/9/P1P1P1P1P/2N1C1NC1/9/1RBAKAB1R w',
    'r1bakab1r/9/1cn3n2/p1p1p1pcp/9/9/P1P1P1P1P/2N1C2C1/9/1RBAKABNR w',
    'r1bakab1r/9/1cn3n2/p3p1pcp/2p6/2P6/P3P1P1P/2N1C2C1/9/1RBAKABNR w',
    'r1bakab1r/9/1cn3n2/p3p1pcp/2p6/9/P1P1P1P1P/1CN1C1N2/9/R1BAKABR1 w',
    'r1bakab1r/9/1cn3nc1/p1p1p3p/6p2/6P2/P1P1P3P/1C2C1N2/9/RNBAKAB1R w',
    'r1bakab1r/9/1cn3nc1/p1p1p3p/6p2/9/P1P1P1P1P/1C2C1N2/9/RNBAKABR1 w',
    'r1bakab1r/9/1cn3nc1/p1p1p3p/6p2/9/P1P1P1P1P/2N1C2C1/9/1RBAKABNR w',
    'r1bakab1r/9/1cn3nc1/p1p3p1p/4p4/2P6/P3P1P1P/2N1C2C1/9/R1BAKABNR w',
    'r1bakab1r/9/1cn3nc1/p1p3p1p/4p4/6P2/P1P1P3P/1C2C1N2/9/RNBAKAB1R w',
    'r1bakab1r/9/1cn3nc1/p1p3p1p/4p4/9/P1P1P1P1P/1C2C1N2/9/RNBAKABR1 w',
    'r1bakab1r/9/1cn3nc1/p1p3p1p/4p4/9/P1P1P1P1P/2N1C2C1/9/1RBAKABNR w',
    'r1bakab1r/9/1cn3nc1/p1p5p/4p1p2/2P6/P3P1P1P/2N1C2C1/9/1RBAKABNR w',
    'r1bakab1r/9/1cn3nc1/p3p1p1p/2p6/2P6/P3P1P1P/2N1C2C1/9/R1BAKABNR w',
    'r1bakab1r/9/1cn3nc1/p3p1p1p/2p6/9/P1P1P1P1P/1C2C1N2/9/RNBAKABR1 w',
    'r1bakab1r/9/1cn3nc1/p3p1p1p/2p6/9/P1P1P1P1P/2N1C2C1/9/1RBAKABNR w',
    'r1bakab1r/9/1cn3nc1/p3p3p/2p3p2/2P6/P3P1P1P/2N1C2C1/9/1RBAKABNR w',
    'r1bakab1r/9/1cn3nc1/p3p3p/2p3p2/6P2/P1P1P3P/1C2C1N2/9/RNBAKABR1 w',
    'r1bakab1r/9/1cn3nc1/p5p1p/2p1p4/6P2/P1P1P3P/1C2C1N2/9/RNBAKABR1 w',
    'r1bakab1r/9/2n1c1nc1/p1p1p1p1p/9/6P2/P1P1P3P/1C4NC1/9/RNBAKABR1 w',
    'r1bakab1r/9/2n1c1nc1/p1p1p3p/6p2/2P6/P3P1P1P/1CN3NC1/9/1RBAKAB1R w',
    'r1bakab1r/9/2n1c1nc1/p1p1p3p/6p2/6P2/P1P1P3P/1CN3NC1/9/R1BAKABR1 w',
    'r1bakab1r/9/2n1c1nc1/p1p1p3p/6p2/9/P1P1P1P1P/1CN1C1N2/9/R1BAKABR1 w',
    'r1bakab1r/9/2n1c1nc1/p3p1p1p/2p6/9/P1P1P1P1P/2N1C1NC1/9/1RBAKAB1R w',
    'r1bakab1r/9/2n3nc1/pcp1p1p1p/9/9/P1P1P1P1P/1C2C1N2/9/RNBAKABR1 w',
    'r1bakab1r/9/2n3nc1/pcp1p3p/6p2/6P2/P1P1P3P/1C2C1N2/9/RNBAKABR1 w',
    'r1bakab1r/9/2n3nc1/pcp1p3p/6p2/9/P1P1P1P1P/2N1C1NC1/9/1RBAKAB1R w',
    'r1bakab2/8r/1cn3nc1/p1p1p1p1p/9/9/P1P1P1P1P/2N1C2C1/9/1RBAKABNR w',
    'r1bakab2/8r/1cn3nc1/p1p1p3p/6p2/2P6/P3P1P1P/2N1C2C1/9/1RBAKABNR w',
    'r1bakab2/8r/1cn3nc1/p3p1p1p/2p6/9/P1P1P1P1P/1CN1C1N2/9/R1BAKABR1 w',
    'r1bakabn1/8r/1cn4c1/p1p1p1p1p/9/9/P1P1P1P1P/2N1C2C1/9/R1BAKABNR w',
    'r1bakabnr/9/1cn1c4/p1p1p1p1p/9/2P6/P3P1P1P/1CN4C1/9/R1BAKABNR w',
    'r1bakabnr/9/1cn4c1/p1p3p1p/4p4/2P6/P3P1P1P/4C2C1/9/RNBAKABNR w',
    'r1bakabnr/9/1cn4c1/p3p1p1p/2p6/2P6/P3P1P1P/4C2C1/9/RNBAKABNR w',
    'r1bakabnr/9/1cn4c1/p3p1p1p/2p6/9/P1P1P1P1P/2N1C2C1/9/R1BAKABNR w',
    'r1bakabnr/9/1cn6/p1p1p1pcp/9/9/P1P1P1P1P/1C2C1N2/9/RNBAKAB1R w',
    'r1bakabnr/9/nc5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C2C4/9/RNBAKABNR w',
    'r1bakabnr/9/nc5c1/p1p1p1p1p/9/9/P1P1P1P1P/4C2C1/9/RNBAKABNR w',
    'r1bakabr1/9/1cn3nc1/p1p1p3p/6p2/2P6/P3P1P1P/2N1C2C1/9/1RBAKABNR w',
    'r1bakabr1/9/1cn3nc1/p3p3p/2p3p2/2P6/P3P1P1P/2N1C1NC1/9/1RBAKAB1R w',
    'r1bakabr1/9/1cn3nc1/p3p3p/2p3p2/6P2/P1P1P3P/1CN1C1N2/9/R1BAKABR1 w',
    'r2akab1r/9/1cn1b1nc1/p1p1p1p1p/9/9/P1P1P1P1P/1C2C1N2/9/RNBAKABR1 w',
    'r2akab1r/9/1cn1b1nc1/p1p1p3p/6p2/9/P1P1P1P1P/1CN1C1N2/9/R1BAKABR1 w',
    'r2akab1r/9/1cn1b1nc1/p1p1p3p/6p2/9/P1P1P1P1P/2N1C1NC1/9/1RBAKAB1R w',
    'r2akab1r/9/1cn1b1nc1/p3p1p1p/2p6/6P2/P1P1P3P/1C2C1N2/9/RNBAKABR1 w',
    'rnbakab1r/9/1c4nc1/p1p1p3p/6p2/6P2/P1P1P3P/1C2C4/9/RNBAKABNR w',
    'rnbakab1r/9/1c4nc1/p1p1p3p/6p2/9/P1P1P1P1P/1C2C1N2/9/RNBAKAB1R w',
    'rnbakab1r/9/1c4nc1/p1p3p1p/4p4/6P2/P1P1P3P/1C2C4/9/RNBAKABNR w',
    'rnbakab1r/9/1c5cn/p1p1p1p1p/9/9/P1P1P1P1P/1C2C4/9/RNBAKABNR w',
    'rnbakab1r/9/1c5cn/p1p1p1p1p/9/9/P1P1P1P1P/4C2C1/9/RNBAKABNR w',
    'rnbakab1r/9/4c1nc1/p1p1p1p1p/9/6P2/P1P1P3P/1C4NC1/9/RNBAKAB1R w',
    'rnbakab1r/9/6nc1/pcp1p1p1p/9/9/P1P1P1P1P/2N1C2C1/9/R1BAKABNR w',
    'rnbakabn1/8r/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C2C4/9/RNBAKABNR w',
    'rnbakabn1/8r/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/4C2C1/9/RNBAKABNR w',
    'rnbakabnr/9/1c3c3/p1p1p1p1p/9/9/P1P1P1P1P/1C2C4/9/RNBAKABNR w',
    'rnbakabnr/9/1c3c3/p1p1p1p1p/9/9/P1P1P1P1P/4C2C1/9/RNBAKABNR w',
    'rnbakabnr/9/1c5c1/p1p1p3p/6p2/9/P1P1P1P1P/1C2C4/9/RNBAKABNR w',
    'rnbakabnr/9/1c5c1/p1p1p3p/6p2/9/P1P1P1P1P/4C2C1/9/RNBAKABNR w',
    'rnbakabnr/9/1c5c1/p1p3p1p/4p4/9/P1P1P1P1P/1C2C4/9/RNBAKABNR w',
    'rnbakabnr/9/1c5c1/p1p3p1p/4p4/9/P1P1P1P1P/4C2C1/9/RNBAKABNR w',
    'rnbakabnr/9/1c5c1/p3p1p1p/2p6/9/P1P1P1P1P/1C2C4/9/RNBAKABNR w',
    'rnbakabnr/9/1c5c1/p3p1p1p/2p6/9/P1P1P1P1P/4C2C1/9/RNBAKABNR w',
    'rnbakabnr/9/3c3c1/p1p1p1p1p/9/9/P1P1P1P1P/1C2C4/9/RNBAKABNR w',
    'rnbakabnr/9/3c3c1/p1p1p1p1p/9/9/P1P1P1P1P/4C2C1/9/RNBAKABNR w',
}

def _build_book():
    book = {}
    lines = list(_BOOK_LINES)
    lines += [' '.join(_mirror_uci(u) for u in line.split())
              for line in _BOOK_LINES]
    for line in lines:
        board, _ = parse_fen(START_FEN)
        for ply, u in enumerate(line.split()):
            color = 'r' if ply % 2 == 0 else 'b'
            move = uci_to_move(u)
            if move not in legal_moves(board, color):
                raise ValueError(f'book line illegal: {line} at {u}')
            if color == 'r':
                fen = to_fen(board, 'r')
                if fen not in _BOOK_EXCLUDE:
                    book.setdefault(fen, move)
            board[move[1]] = board[move[0]]
            board[move[0]] = None
    return book

BOOK = _build_book()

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
        eng = Engine(depth=5)
        t0 = time.time()
        m, s = eng.best_move(b, 'b') if False else (None, None)
        # 黑方在红炮二平五之后应招
        b2, _ = parse_fen(START_FEN)
        frm, to = uci_to_move('h2e2')  # 炮二平五（红右炮到中）
        b2[to] = b2[frm]; b2[frm] = None
        m, s = eng.best_move(b2, 'b')
        print('black reply to 炮二平五:', move_to_uci(m), 'score', s,
              'nodes', eng.nodes, 'time', round(time.time()-t0, 2))
