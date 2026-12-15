#!/usr/bin/env python3
"""第三十三轮 step3.5 补丁：NMP 防护 + persistent TT（代际老化）。
用法: python3 apply_step35.py <in.py> <out.py>
- NMP: 新增 allow_null 参数（默认 True，向后兼容）；空着递归传
  False 实现"禁止连续两次空着"；残局禁用（双方大子合计 <=5 跳过）。
  其余条件与现行一致（R=2/depth>=3/静态>=beta/非被将/大子>=3）。
- TT: 移植 v5.21 已验设计：tt_persistent 默认 True，best_move 不清
  表、只 _tt_age_step 老化一代；_tt_store 异键同代深层保护、旧代让位；
  代际回绕整表清。tt_persistent=False 时行为与基底逐字一致。
"""
import ast
import sys

src = open(sys.argv[1]).read()

# 1) __init__ 签名 + 代际字段
old = """    def __init__(self, depth=6, time_limit=6.0, use_book=True,
                 tt_mode='flat', mate_scan=True):"""
assert src.count(old) == 1
src = src.replace(old, """    def __init__(self, depth=6, time_limit=6.0, use_book=True,
                 tt_mode='flat', mate_scan=True, tt_persistent=True):""", 1)
old = """        self.mate_scan = mate_scan"""
assert src.count(old) == 1
src = src.replace(old, """        self.mate_scan = mate_scan
        self.tt_persistent = tt_persistent""", 1)
old = """            self.tt_occ = bytearray(n)
            self.tt_count = 0"""
assert src.count(old) == 1
src = src.replace(old, """            self.tt_occ = bytearray(n)
            self.tt_gen = bytearray(n)
            self.tt_count = 0
            self.tt_gen_cur = 1""", 1)

# 2) _tt_age_step / new_game（插在 _tt_probe 之前）
old = """    def _tt_probe(self, h):"""
assert src.count(old) == 1
src = src.replace(old, """    def _tt_age_step(self):
        \"\"\"代际老化一步（v5.21 已验设计）：代际 +1，旧条目变陈旧
        （探针仍可命中全键一致的真置换；存入时异键陈旧条目让位）。
        代际回绕时整表清空，防代际别名误认。\"\"\"
        if self.tt_gen_cur >= 255:
            self.tt_occ = bytearray(self.TT_SIZE)
            self.tt_gen = bytearray(self.TT_SIZE)
            self.tt_count = 0
            self.tt_gen_cur = 1
        else:
            self.tt_gen_cur += 1

    def new_game(self):
        \"\"\"整局复用同一实例时新局调用一次（等价老化一步；runner
        每局新建实例时可不调用）。\"\"\"
        if self.tt_mode == 'flat':
            self._tt_age_step()
        else:
            self.tt.clear()

    def _tt_probe(self, h):""", 1)

# 3) _tt_store 代际感知替换
old = """            elif self.tt_keys[idx] != h and self.tt_depths[idx] > depth:
                return  # 深度优先替换：浅层不挤掉深层异键条目
            self.tt_keys[idx] = h
            self.tt_scores[idx] = val
            self.tt_depths[idx] = depth
            self.tt_flags[idx] = flag
            self.tt_moves[idx] = bestm[0] * 90 + bestm[1]
            return"""
assert src.count(old) == 1
src = src.replace(old, """            elif self.tt_keys[idx] != h \\
                    and self.tt_gen[idx] == self.tt_gen_cur \\
                    and self.tt_depths[idx] > depth:
                return  # 深度优先替换：同代浅层不挤掉深层异键条目；
                # 非本代的异键旧条目直接让位（代际老化）
            self.tt_keys[idx] = h
            self.tt_scores[idx] = val
            self.tt_depths[idx] = depth
            self.tt_flags[idx] = flag
            self.tt_moves[idx] = bestm[0] * 90 + bestm[1]
            self.tt_gen[idx] = self.tt_gen_cur
            return""", 1)

# 4) best_move 不再整表清空（persistent 时只老化）
old = """        if self.tt_mode == 'flat':
            self.tt_occ = bytearray(self.TT_SIZE)
            self.tt_count = 0
        else:
            self.tt.clear()"""
assert src.count(old) == 1
src = src.replace(old, """        if self.tt_persistent:
            if self.tt_mode == 'flat':
                self._tt_age_step()  # 跨步保留：不清空，只老化一代
        elif self.tt_mode == 'flat':
            self.tt_occ = bytearray(self.TT_SIZE)
            self.tt_gen = bytearray(self.TT_SIZE)
            self.tt_count = 0
            self.tt_gen_cur = 1
        else:
            self.tt.clear()""", 1)

# 5) NMP 防护：allow_null 参数 + 连空禁止 + 残局禁用
old = """    def search(self, board, color, depth, alpha, beta, ply, h, big_r, big_b):"""
assert src.count(old) == 1
src = src.replace(old, """    def search(self, board, color, depth, alpha, beta, ply, h, big_r, big_b,
               allow_null=True):""", 1)
old = """        # 空着裁剪（同 v5.4 条件）
        if depth >= 3 and ply > 0 and beta < 90000 and not checked:"""
assert src.count(old) == 1
src = src.replace(old, """        # 空着裁剪（v5.28 防护：禁止连续两次空着 allow_null、残局
        # 双方大子合计<=5 禁用；其余同 v5.4 条件 R=2）
        if depth >= 3 and ply > 0 and beta < 90000 and not checked \\
                and allow_null and big_r + big_b > 5:""", 1)
old = """                    val = -self.search(board, opp, depth - 3, -beta, -beta + 1,
                                       ply + 1, h ^ ZOBRIST_SIDE, big_r, big_b)"""
assert src.count(old) == 1
src = src.replace(old, """                    val = -self.search(board, opp, depth - 3, -beta, -beta + 1,
                                       ply + 1, h ^ ZOBRIST_SIDE, big_r, big_b,
                                       allow_null=False)""", 1)

ast.parse(src)
open(sys.argv[2], 'w').write(src)
print('step3.5 applied ->', sys.argv[2])
