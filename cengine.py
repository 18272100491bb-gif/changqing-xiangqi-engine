#!/usr/bin/env python3
"""第三十六轮 C 搜索移植第二阶段接入层（ctypes）。

cengine.Engine 与 engine_v516r.Engine 接口同构（构造 kwargs、best_move、
last_stats），可直接作为验明正身运行器的引擎臂：搜索/qsearch/TT/
根选着全在 C（csearch.c，常驻棋盘+eval_c.c），开局库仍走 Python
（BOOK 构建在 engine_v516r，时机与 Python best_move 一致：清表 →
合法着 → 查书 → 搜索）。棋盘工具函数（parse_fen/legal_moves/
in_check/to_fen/evaluate/move_to_uci/uci_to_move）转引
engine_v516r——语义与 C 侧已经等价门对拍，运行器用它们做棋局
管理与日志，不影响臂本身的选着。

构建：gcc -O3 -shared -fPIC csearch.c eval_c.c → _csearch.so
（csearch.c 内部 #include cboard.c）。构建哈希由清单
extra_files_sha256 验明正身（见 gen_manifest_r36_c.py）。
"""
import ctypes, os, subprocess, time

import engine_v516r as _py

BASE = os.path.dirname(os.path.abspath(__file__))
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

_lib = None


def _load():
    global _lib
    if _lib is not None:
        return _lib
    so = os.path.join(BASE, '_csearch.so')
    srcs = [os.path.join(BASE, s) for s in
            ('csearch.c', 'cboard.c', 'eval_c.c', 'eval_tables.h',
             'zobrist_tables.h')]
    if not os.path.exists(so) or \
            os.path.getmtime(so) < max(os.path.getmtime(s) for s in srcs):
        subprocess.run(['gcc', '-O3', '-shared', '-fPIC', '-o', so,
                        os.path.join(BASE, 'csearch.c'),
                        os.path.join(BASE, 'eval_c.c'),
                        '-I', BASE], check=True)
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
    _lib = lib
    return lib


def _encode(board):
    return bytes(_CODE[p] if p is not None else 255 for p in board)


class Engine:
    """接口同 engine_v516r.Engine（定版口径 kwargs）。"""

    def __init__(self, depth=6, time_limit=6.0, use_book=True,
                 tt_mode='flat', mate_scan=True):
        if tt_mode != 'flat':
            raise ValueError('C engine implements flat TT only')
        self.depth = depth
        self.time_limit = time_limit
        self.use_book = use_book
        self.tt_mode = tt_mode
        self.mate_scan = mate_scan
        self.nodes = 0
        self.last_stats = {}
        self._lib = _load()

    def best_move(self, board, color, seen=None, max_nodes=0):
        lib = self._lib
        t_start = time.time()
        lib.cs_reset()
        self.nodes = 0
        moves = _py.legal_moves(board, color)
        if not moves:
            self.last_stats = {'completed_depth': 0, 'book': False,
                               'nodes': 0, 'seconds': 0.0}
            return None, -100000
        # 开局库（仅红方；与 Python best_move 同位置、同判据）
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
        ok = lib.cs_root(_encode(board), 0 if color == 'r' else 1,
                         self.depth, tl, 1 if self.mate_scan else 0,
                         max_nodes, ctypes.byref(out_move),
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
                 'seconds': round(time.time() - t_start, 3)}
        if scan[0].value:
            stats.update({'root_tie_group': scan[2].value,
                          'root_rechecked': scan[3].value,
                          'root_deepened': scan[4].value,
                          'root_recheck_aborted': scan[5].value,
                          'root_band': scan[6].value})
        self.last_stats = stats
        m = out_move.value
        return (m // 90, m % 90), out_score.value
