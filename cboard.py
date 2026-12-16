#!/usr/bin/env python3
"""第三十五轮 C 移植第一阶段接入层（ctypes）：编译 cboard.c + eval_c.c
为 _cboard.so 并加载。棋盘编码与 eval_c.c 一致：90 格，-1（字节 255）
为空，0..13 = R N B A K C P r n b a k c p。color：0=红 1=黑。
着法编码：from*90 + to。
"""
import ctypes, os, subprocess

BASE = os.path.dirname(os.path.abspath(__file__))
_PIECES = 'RNBAKCP' + 'rnbakcp'
_CODE = {p: i for i, p in enumerate(_PIECES)}
_lib = None


def _load():
    global _lib
    if _lib is not None:
        return _lib
    so = os.path.join(BASE, '_cboard.so')
    srcs = [os.path.join(BASE, 'cboard.c'), os.path.join(BASE, 'eval_c.c'),
            os.path.join(BASE, 'eval_tables.h'),
            os.path.join(BASE, 'zobrist_tables.h')]
    if not os.path.exists(so) or \
            os.path.getmtime(so) < max(os.path.getmtime(s) for s in srcs):
        subprocess.run(['gcc', '-O3', '-shared', '-fPIC', '-o', so,
                        srcs[0], srcs[1], '-I', BASE], check=True)
    lib = ctypes.CDLL(so)
    lib.bd_gen.restype = ctypes.c_int
    lib.bd_gen.argtypes = [ctypes.c_int, ctypes.POINTER(ctypes.c_int)]
    lib.bd_perft.restype = ctypes.c_longlong
    lib.bd_perft.argtypes = [ctypes.c_int, ctypes.c_int]
    lib.bd_eval.restype = ctypes.c_int
    lib.bd_in_check.restype = ctypes.c_int
    lib.bd_in_check.argtypes = [ctypes.c_int]
    lib.bd_gen2.restype = ctypes.c_int
    lib.bd_gen2.argtypes = [ctypes.c_int, ctypes.c_int,
                            ctypes.POINTER(ctypes.c_int)]
    lib.bd_has_legal.restype = ctypes.c_int
    lib.bd_has_legal.argtypes = [ctypes.c_int, ctypes.c_int]
    lib.bd_attacked.restype = ctypes.c_int
    lib.bd_attacked.argtypes = [ctypes.c_int, ctypes.c_int]
    lib.bd_attacked_all.restype = None
    lib.bd_attacked_all.argtypes = [ctypes.c_int, ctypes.c_char_p]
    lib.bd_fen.restype = None
    lib.bd_fen.argtypes = [ctypes.c_int, ctypes.c_char_p]
    lib.bd_zobrist.restype = ctypes.c_ulonglong
    lib.bd_zobrist.argtypes = [ctypes.c_int]
    lib.bd_make.argtypes = [ctypes.c_int]
    lib.bd_set.argtypes = [ctypes.c_char_p]
    lib.bd_get.argtypes = [ctypes.c_char_p]
    _lib = lib
    return lib


def encode(board):
    return bytes(_CODE[p] if p is not None else 255 for p in board)


def decode(buf):
    return [None if v == 255 else _PIECES[v] for v in buf]


def set_board(board):
    _load().bd_set(encode(board))


def get_board():
    lib = _load()
    buf = ctypes.create_string_buffer(90)
    lib.bd_get(buf)
    return decode(buf.raw)


def gen(color):
    lib = _load()
    buf = (ctypes.c_int * 256)()
    n = lib.bd_gen(color, buf)
    return [(buf[i] // 90, buf[i] % 90) for i in range(n)]


def make(move):
    _load().bd_make(move[0] * 90 + move[1])


def unmake():
    _load().bd_unmake()


def perft(color, depth):
    return _load().bd_perft(color, depth)


def evaluate():
    return _load().bd_eval()


def in_check(color):
    return bool(_load().bd_in_check(color))


def gen2(color, captures_only=False):
    """bd_gen2：合法着（有序）；captures_only=True 时仅吃子着。"""
    lib = _load()
    buf = (ctypes.c_int * 512)()
    n = lib.bd_gen2(color, 1 if captures_only else 0, buf)
    return [(buf[i] // 90, buf[i] % 90) for i in range(n)]


def has_legal(color, checked):
    return bool(_load().bd_has_legal(color, 1 if checked else 0))


def attacked(sq, by):
    return bool(_load().bd_attacked(sq, by))


def attacked_all(by):
    lib = _load()
    buf = ctypes.create_string_buffer(90)
    lib.bd_attacked_all(by, buf)
    return buf.raw


def fen(color):
    lib = _load()
    buf = ctypes.create_string_buffer(100)
    lib.bd_fen(color, buf)
    return buf.value.decode()


def zobrist(color):
    return _load().bd_zobrist(color)
