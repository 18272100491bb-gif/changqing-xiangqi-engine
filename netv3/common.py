#!/usr/bin/env python3
"""网络 v2 特征公共代码:棋盘、左右规范化(折叠的正确形态)、朴素折叠、王相对。

坐标沿用 v1(prep_data.py):sq=y*9+x,y=0 黑底线;code 0..13=RNBAKCP rnbakcp;
perspective 0=红 1=黑,黑视角翻 y 使己方底线恒 y_c=9。特征 idx=((rel*7)+type)*90+sq_c。

三种左右处理(实验臂对应):
- raw:   v1 原样,90 格全展开,靠随机镜像增广学对称(没收敛,镜像差中位~220咱分)
- fold:  朴素逐子折叠 x->min(x,8-x),50 格/子种。镜像恒等,但丢子与子同翼/异翼关系
         (车炮同翼攻势和分翼在输入上不可分)——这是它要被实测的原因,不是默认答案
- canon: 逐视角规范化朝向。己王离中路按己王、己王居中对方离中按对方王、双王居中
         按反对称标量 D 的符号(D=0 再字典序兜底)。镜像局面的规范形逐字相同 =>
         静态分恒等;相对位置全保留。皮卡鱼 K6H4 的 mid-mirror 是同一思路
         (Pikafish/src/nnue/features/k6h4.h),这里是自写的简单版,不抄它的编码表。
"""
import hashlib

PIECE = {c: i for i, c in enumerate('RNBAKCP')}   # K=4
KING = 4

def parse_fen(fen):
    rows = fen.split()[0].split('/')
    assert len(rows) == 10, fen
    out = []
    for y, row in enumerate(rows):
        x = 0
        for ch in row:
            if ch.isdigit(): x += int(ch)
            else:
                out.append((y * 9 + x, PIECE[ch.upper()] + (0 if ch.isupper() else 7))); x += 1
        assert x == 9, fen
    side = 0 if len(fen.split()) < 2 or fen.split()[1] == 'w' else 1
    return out, side

def to_fen(pieces, side):
    b = [None] * 90
    for sq, c in pieces: b[sq] = 'RNBAKCP'[c % 7] if c < 7 else 'rnbakcp'[c % 7]
    rows = []
    for y in range(10):
        row = ''; e = 0
        for x in range(9):
            p = b[y * 9 + x]
            if p is None: e += 1
            else:
                if e: row += str(e); e = 0
                row += p
        if e: row += str(e)
        rows.append(row)
    return '/'.join(rows) + (' w' if side == 0 else ' b')

def apply_move(pieces, side, uci):
    """UCI 着法落到 pieces 上(合法性由棋谱/皮卡鱼保证,这里只摆子)。"""
    def sq(s): return (9 - int(s[1])) * 9 + (ord(s[0]) - 97)
    fr, to = sq(uci[:2]), sq(uci[2:4])
    d = dict(pieces)
    assert fr in d, (uci, to_fen(pieces, side))
    d[to] = d.pop(fr)
    return sorted(d.items()), 1 - side

def in_check(pieces, side):
    """沿用 root-recheck/analyze_root_recheck.py 的判定(139,698 手棋谱对过,0 不符),
    只换了棋盘表示。"""
    b = [None] * 90
    for sq, c in pieces: b[sq] = 'RNBAKCP'[c % 7] if c < 7 else 'rnbakcp'[c % 7]
    turn = 'r' if side == 0 else 'b'
    ki = b.index('K' if turn == 'r' else 'k'); x, y = ki % 9, ki // 9
    enemy = str.islower if turn == 'r' else str.isupper
    for dx, dy in ((1,0),(-1,0),(0,1),(0,-1)):
        screens = 0; cx, cy = x+dx, y+dy
        while 0 <= cx < 9 and 0 <= cy < 10:
            p = b[cy*9+cx]
            if p:
                screens += 1
                if screens == 1 and enemy(p) and (p.upper() == 'R' or (p.upper() == 'K' and dx == 0)): return True
                if screens == 2:
                    if enemy(p) and p.upper() == 'C': return True
                    break
            cx += dx; cy += dy
    for dx, dy in ((1,2),(-1,2),(1,-2),(-1,-2),(2,1),(2,-1),(-2,1),(-2,-1)):
        nx, ny = x+dx, y+dy
        if not (0 <= nx < 9 and 0 <= ny < 10): continue
        p = b[ny*9+nx]
        if not p or not enemy(p) or p.upper() != 'N': continue
        leg = (nx, ny-(1 if dy > 0 else -1)) if abs(dy) == 2 else (nx-(1 if dx > 0 else -1), ny)
        if b[leg[1]*9+leg[0]] is None: return True
    if turn == 'r': cands, want = [(x,y-1,True),(x-1,y,y>=5),(x+1,y,y>=5)], 'p'
    else: cands, want = [(x,y+1,True),(x-1,y,y<=4),(x+1,y,y<=4)], 'P'
    return any(ok and 0 <= cx < 9 and 0 <= cy < 10 and b[cy*9+cx] == want
               for cx, cy, ok in cands)

def persp_pieces(pieces, perspective):
    """[(rel,type,y_c,x)] rel0=己方。黑视角翻 y。"""
    out = []
    for sq, code in pieces:
        red = code < 7
        rel = 0 if (red == (perspective == 0)) else 1
        y, x = divmod(sq, 9)
        if perspective == 1: y = 9 - y
        out.append((rel, code % 7, y, x))
    return out

# 反对称标量 D 的系数:只依赖 (rel,type,y,|x-4|),符号取 x-4 的符号,
# 所以 D(镜像) == -D 严格成立。系数是固定哈希伪随机 31 位奇数,
# D 撞 0 的非对称局面极罕见,真撞上走字典序兜底,恒等性不靠运气。
def _coef(rel, t, y, ax):
    h = hashlib.sha256(f"netv2-canon|{rel}|{t}|{y}|{ax}".encode()).digest()
    return int.from_bytes(h[:4], 'little') | 1
COEF = {(r, t, y, a): _coef(r, t, y, a)
        for r in (0, 1) for t in range(7) for y in range(10) for a in range(1, 5)}

def canon_mirror(pp):
    """pp=视角坐标子列表。返回 True=要左右翻才到规范形。
    规则对镜像严格反对称:每条判据在镜像下都反号,平局只剩真对称局面。"""
    kx = {rel: x for rel, t, y, x in pp if t == KING}
    for rel in (0, 1):                      # 先己王,再对方王
        if kx[rel] != 4: return kx[rel] > 4
    d = sum(COEF[(r, t, y, abs(x - 4))] * (1 if x > 4 else -1)
            for r, t, y, x in pp if x != 4)
    if d != 0: return d > 0
    a = tuple(sorted(pp)); b = tuple(sorted((r, t, y, 8 - x) for r, t, y, x in pp))
    return b < a

# align:跟 canon 同样构造性镜像恒等,但双王居中时不拿哈希定左右。
# 哈希 D 把相似局面伪随机翻面——镜像对确实合并了,数据却没在左右两半表之间
# 共享,本地 canon 臂 val 0.01236 比 v1 0.01178 差就是这个(双王居中占大头)。
# align 按翼重定朝向:重翼恒到左边,车炮同翼的攻势形状在表里只学一份。
# 三条判据全是反对称标量(镜像下逐条反号),全平才落回哈希/字典序兜底。
_WING_W = (6, 3, 1, 1, 0, 3, 1)          # R N B A K C P
def align_mirror(pp):
    kx = {rel: x for rel, t, y, x in pp if t == KING}
    for rel in (0, 1):
        if kx[rel] != 4: return kx[rel] > 4
    def w(r, t): return _WING_W[t] * (2 if r == 0 else 3)   # 对方攻势翼权重高一档
    s1 = sum(w(r, t) * (x - 4) for r, t, y, x in pp)
    if s1: return s1 > 0
    s2 = sum(w(r, t) * (x - 4) * ((9 - y) if r == 0 else y) for r, t, y, x in pp)
    if s2: return s2 > 0
    s3 = sum(w(r, t) * (1 if x > 4 else -1) for r, t, y, x in pp if x != 4)
    if s3: return s3 > 0
    d = sum(COEF[(r, t, y, abs(x - 4))] * (1 if x > 4 else -1)
            for r, t, y, x in pp if x != 4)
    if d != 0: return d > 0
    a = tuple(sorted(pp)); b = tuple(sorted((r, t, y, 8 - x) for r, t, y, x in pp))
    return b < a

MIRROR_RULE = {'canon': canon_mirror, 'align': align_mirror}

def feats(pieces, perspective, mode):
    """mode: raw|fold|canon|align。返回排序后的特征 idx 列表。"""
    pp = persp_pieces(pieces, perspective)
    if mode in MIRROR_RULE and MIRROR_RULE[mode](pp):
        pp = [(r, t, y, 8 - x) for r, t, y, x in pp]
    out = []
    for r, t, y, x in pp:
        if mode == 'fold':
            out.append(((r * 7) + t) * 50 + y * 5 + min(x, 8 - x))
        else:
            out.append(((r * 7) + t) * 90 + y * 9 + x)
    return sorted(out)

def king_rel_feats(pieces, perspective, rule='canon'):
    """王相对增量特征(定朝向之后算):rel x 6 非王子种 x dx(-4..5) x dy(-9..2)=1440。
    子种顺序 RNBAKCP 去掉 K:0R 1N 2B 3A 5C 6P -> 0..5。rule=canon|align。"""
    pp = persp_pieces(pieces, perspective)
    if MIRROR_RULE[rule](pp):
        pp = [(r, t, y, 8 - x) for r, t, y, x in pp]
    ky, kx = next((y, x) for r, t, y, x in pp if r == 0 and t == KING)
    tmap = {0:0, 1:1, 2:2, 3:3, 5:4, 6:5}
    out = []
    for r, t, y, x in pp:
        if t == KING: continue
        dx, dy = x - kx, y - ky
        assert -4 <= dx <= 5 and -9 <= dy <= 2, (dx, dy, kx, ky)
        out.append(((r * 6 + tmap[t]) * 10 + (dx + 4)) * 12 + (dy + 9))
    return sorted(out)

def mirror_pieces(pieces):
    return sorted(((sq // 9) * 9 + (8 - sq % 9), c) for sq, c in pieces)

def pieces_from_raw_feats(fr):
    """v1 npz 红视角特征 -> pieces(红视角没翻 y)。"""
    out = []
    for idx in fr:
        if idx >= 1260: continue
        rel, rem = divmod(int(idx), 630); t, sq = divmod(rem, 90)
        out.append((sq, t + (0 if rel == 0 else 7)))
    return sorted(out)

def key_of(pieces, side):
    return (side, tuple(sorted(pieces)))
