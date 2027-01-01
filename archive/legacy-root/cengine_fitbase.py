#!/usr/bin/env python3
"""第四十轮拟合候选臂接入层（B/C 臂共用基座）。

cengine_fit.Engine（B：拟合权重 + 原阈值）与 cengine_fitalign.Engine
（C：拟合权重 + 对齐阈值，k=1.288）与 cengine.Engine 接口同构
（构造 kwargs / best_move / last_stats），差别仅在搜索 .so：
r40_variants/_csearch_fit.so / _csearch_fitalign.so，由
r40_variants/ 下的变体源码按线一验证过的配方构建
（gcc -O3 -shared -fPIC <csearch 变体>.c eval_c_fit.c
 -I r40_variants -I 仓库根；eval_tables.h 取 r40_variants 的拟合表，
 zobrist_tables.h / cboard.c 取仓库根——与 gen_fitted_eval.py 的
 align_build 构建逐字同法，变体源码与 align_build 产物逐字节一致，
 已过 7,677 局面逐值全等验证门，见 refit-align-r40.md）。

构建时机与 cengine._load 同法：.so 缺失或旧于任一源文件时重编译。
棋盘工具函数转引 engine_v516r，与 cengine 逐字一致（运行器用它们
做棋局管理与日志；evaluate 为 Python 规格评估，仅日志用）。
仓库默认引擎（cengine / _csearch.so）不受影响。
"""
import ctypes, os, subprocess, time

import engine_v516r as _py

BASE = os.path.dirname(os.path.abspath(__file__))
VDIR = os.path.join(BASE, 'r40_variants')
_PIECES = 'RNBAKCP' + 'rnbakcp'
_CODE = {p: i for i, p in enumerate(_PIECES)}

parse_fen = _py.parse_fen
to_fen = _py.to_fen
legal_moves = _py.legal_moves
in_check = _py.in_check
evaluate = _py.evaluate
move_to_uci = _py.move_to_uci
uci_to_move = _py.uci_to_move
START_FEN = _py.START_FEN


def _load_variant(c_stem, so_name):
    so = os.path.join(VDIR, so_name)
    srcs = [os.path.join(VDIR, c_stem + '.c'),
            os.path.join(VDIR, 'eval_c_fit.c'),
            os.path.join(VDIR, 'eval_tables.h'),
            os.path.join(BASE, 'cboard.c'),
            os.path.join(BASE, 'zobrist_tables.h')]
    if not os.path.exists(so) or \
            os.path.getmtime(so) < max(os.path.getmtime(s) for s in srcs):
        subprocess.run(['gcc', '-O3', '-shared', '-fPIC', '-o', so,
                        os.path.join(VDIR, c_stem + '.c'),
                        os.path.join(VDIR, 'eval_c_fit.c'),
                        '-I', VDIR, '-I', BASE], check=True)
    lib = ctypes.CDLL(so)
    lib.cs_root.restype = ctypes.c_int
    lib.cs_root.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int,
                            ctypes.c_double, ctypes.c_int,
                            ctypes.c_longlong] + \
                           [ctypes.POINTER(ctypes.c_int)] + \
                           [ctypes.POINTER(ctypes.c_int)] + \
                           [ctypes.POINTER(ctypes.c_longlong)] + \
                           [ctypes.POINTER(ctypes.c_int)] + \
                           [ctypes.POINTER(ctypes.c_long)] + \
                           [ctypes.POINTER(ctypes.c_int)] * 7
    lib.cs_reset.restype = None
    lib.cs_seen_clear.restype = None
    lib.cs_seen_add.restype = None
    lib.cs_seen_add.argtypes = [ctypes.c_char_p]
    lib.cs_set_flags.restype = None
    lib.cs_set_flags.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int]
    lib.cs_last_salvaged.restype = ctypes.c_int
    lib.cs_last_main_frac.restype = ctypes.c_double
    lib.cs_iter_times.restype = ctypes.c_int
    lib.cs_iter_times.argtypes = [ctypes.POINTER(ctypes.c_double),
                                  ctypes.c_int]
    lib.cs_counters.restype = None
    lib.cs_counters.argtypes = [ctypes.POINTER(ctypes.c_longlong)] * 3 + \
                               [ctypes.POINTER(ctypes.c_longlong)]
    return lib


def _encode(board):
    return bytes(_CODE[p] if p is not None else 255 for p in board)


class _VariantEngine:
    """与 cengine.Engine 逐项同构，_lib 由子类按变体绑定。"""

    C_STEM = None
    SO_NAME = None
    _lib = None

    def __init__(self, depth=6, time_limit=6.0, use_book=True,
                 tt_mode='flat', mate_scan=True, tmfix=True,
                 qsfix=True, lazyeval=False, node_budget=6049792):
        if tt_mode != 'flat':
            raise ValueError('C engine implements flat TT only')
        self.depth = depth
        self.time_limit = time_limit
        self.use_book = use_book
        self.tt_mode = tt_mode
        self.mate_scan = mate_scan
        self.tmfix = tmfix
        self.qsfix = qsfix
        self.lazyeval = lazyeval
        self.node_budget = node_budget
        self.nodes = 0
        self.last_stats = {}
        cls = type(self)
        if cls._lib is None:
            cls._lib = _load_variant(cls.C_STEM, cls.SO_NAME)
        self._lib = cls._lib

    def iter_times(self):
        buf = (ctypes.c_double * 128)()
        n = self._lib.cs_iter_times(buf, 128)
        return [buf[i] for i in range(min(n, 128))]

    def best_move(self, board, color, seen=None, max_nodes=0):
        lib = self._lib
        t_start = time.time()
        lib.cs_reset()
        lib.cs_set_flags(1 if self.tmfix else 0,
                         1 if self.qsfix else 0,
                         1 if self.lazyeval else 0)
        self.nodes = 0
        moves = _py.legal_moves(board, color)
        if not moves:
            self.last_stats = {'completed_depth': 0, 'book': False,
                               'nodes': 0, 'seconds': 0.0}
            return None, -100000
        if self.use_book and color == 'r':
            bm = _py.BOOK.get(_py.to_fen(board, color))
            if bm is not None and bm in moves:
                cap = board[bm[1]]
                board[bm[1]] = board[bm[0]]
                board[bm[0]] = None
                repeat = bool(seen) and _py.to_fen(board, 'b') in seen
                board[bm[0]] = board[bm[1]]
                board[bm[1]] = cap
                if not repeat:
                    self.last_stats = {
                        'completed_depth': 0, 'book': True, 'nodes': 0,
                        'seconds': round(time.time() - t_start, 3)}
                    return bm, _py.evaluate(board)
        lib.cs_seen_clear()
        if seen:
            for fen in seen:
                lib.cs_seen_add(fen.encode())
        out_move = ctypes.c_int(-1)
        out_score = ctypes.c_int(0)
        out_nodes = ctypes.c_longlong(0)
        out_completed = ctypes.c_int(0)
        out_tt = ctypes.c_long(0)
        scan = [ctypes.c_int(0) for _ in range(7)]
        tl = self.time_limit if self.time_limit else 0.0
        if max_nodes > 0:
            cap = max_nodes
        elif self.node_budget:
            cap = int(self.node_budget)
            tl = 0.0
        else:
            cap = 0
        ok = lib.cs_root(_encode(board), 0 if color == 'r' else 1,
                         self.depth, tl, 1 if self.mate_scan else 0,
                         cap, ctypes.byref(out_move),
                         ctypes.byref(out_score), ctypes.byref(out_nodes),
                         ctypes.byref(out_completed), ctypes.byref(out_tt),
                         *[ctypes.byref(s) for s in scan])
        if not ok:
            self.last_stats = {'completed_depth': 0, 'book': False,
                               'nodes': 0, 'seconds': 0.0}
            return None, -100000
        self.nodes = out_nodes.value
        stats = {'completed_depth': out_completed.value, 'book': False,
                 'nodes': out_nodes.value, 'tt_size': out_tt.value,
                 'mate_scan_worst': (scan[1].value if scan[0].value
                                     else None),
                 'seconds': round(time.time() - t_start, 3),
                 'salvaged': lib.cs_last_salvaged(),
                 'main_frac': round(lib.cs_last_main_frac(), 4)}
        _qs = ctypes.c_longlong(0)
        _ls = ctypes.c_longlong(0)
        _lt = ctypes.c_longlong(0)
        _hist = (ctypes.c_longlong * 6)()
        lib.cs_counters(ctypes.byref(_qs), ctypes.byref(_ls),
                        ctypes.byref(_lt), _hist)
        stats['qsfix_triggers'] = _qs.value
        stats['lazy_skips'] = _ls.value
        stats['lazy_total'] = _lt.value
        stats['lazy_hist'] = [int(x) for x in _hist]
        if scan[0].value:
            stats.update({'root_tie_group': scan[2].value,
                          'root_rechecked': scan[3].value,
                          'root_deepened': scan[4].value,
                          'root_recheck_aborted': scan[5].value,
                          'root_band': scan[6].value})
        self.last_stats = stats
        m = out_move.value
        return (m // 90, m % 90), out_score.value


class FitEngine(_VariantEngine):
    C_STEM = 'csearch_fit'
    SO_NAME = '_csearch_fit.so'


class FitAlignEngine(_VariantEngine):
    C_STEM = 'csearch_fitalign'
    SO_NAME = '_csearch_fitalign.so'
