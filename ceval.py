#!/usr/bin/env python3
"""第三十四轮 C 骨架接入层：gcc 编译 eval_c.c 为共享库，cffi dlopen 加载。
evaluate_c(board) 与 engine_v528.evaluate 同签名（board = 90 格
None/单字符列表），内部转换编码后调 C。编译产物 _ceval34.so 落仓库根。
"""
import os, subprocess, sys

BASE = os.path.dirname(os.path.abspath(__file__))
_PIECES = 'RNBAKCP' + 'rnbakcp'
_CODE = {p: i for i, p in enumerate(_PIECES)}
_lib = None
_ffi = None


def _load():
    global _lib, _ffi
    if _lib is not None:
        return _lib
    from cffi import FFI
    _ffi = FFI()
    _ffi.cdef("int eval_board(const signed char *board);")
    so = os.path.join(BASE, '_ceval34.so')
    srcs = [os.path.join(BASE, 'eval_c.c'),
            os.path.join(BASE, 'eval_tables.h')]
    if not os.path.exists(so) or \
            os.path.getmtime(so) < max(os.path.getmtime(s) for s in srcs):
        subprocess.run(['gcc', '-O2', '-shared', '-fPIC',
                        '-o', so, srcs[0], '-I', BASE], check=True)
    _lib = _ffi.dlopen(so)
    return _lib


def evaluate_c(board):
    lib = _load()
    return lib.eval_board(bytes([_CODE[p] if p is not None else 255
                                 for p in board]))


def evaluate_c_raw(buf):
    """buf 为已编码 bytes(90)，测纯 C 调用成本用。"""
    lib = _load()
    return lib.eval_board(buf)


def encode(board):
    return bytes(_CODE[p] if p is not None else 255 for p in board)
