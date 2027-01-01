#!/usr/bin/env python3
"""Cheap public baseline checks. Known frozen search defects are explicit xfails."""
import ctypes as C
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "engine"
PIECES = "RNBAKCPrnbakcp"
START = "rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C5C1/9/RNBAKABNR w"
MATE = "3k5/3RR4/9/9/9/9/9/4K4/9/9 b"
STALEMATE = "8R/6R2/3k5/9/9/9/9/4K2P1/9/9 b"
TT_POSITION = "3k5/9/9/9/2R6/2P6/9/4RK3/9/9 w"
# Exact legal positions in the pinned v3 black and full red books.
BOOK_POSITIONS = [
    ("black-book-v3.json", "rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/4C2C1/9/RNBAKABNR b", "h9g7"),
    ("red-book-full.json", "rnbakabnr/9/7c1/p1p1C1p1p/9/9/P1P1P1P1P/c6C1/9/R1BAKABNR w", "h2h4"),
]


def encode(fen):
    layout, side = fen.split()[:2]
    rows = layout.split("/")
    assert len(rows) == 10 and side in ("w", "b")
    squares = []
    for row in rows:
        expanded = []
        for char in row:
            expanded.extend([255] * int(char) if char.isdigit() else [PIECES.index(char)])
        assert len(expanded) == 9
        squares.extend(expanded)
    return bytes(squares), 0 if side == "w" else 1


def configure(lib):
    lib.cs_nnue_load.argtypes = [C.c_char_p]
    assert lib.cs_nnue_load(str(ENGINE / "nextsp-s7-net.bin").encode()) == 0
    lib.cs_set_nnue(1)
    lib.cs_set_nnue_inc(1)
    lib.cs_set_nnue_threat(1)
    lib.cs_set_flags(1, 1, 0)
    lib.cs_set_qcheck(1, 1)
    lib.cs_set_rep(2)
    lib.cs_q_set(5)
    lib.cs_set_real_king(1)
    lib.cs_set_check_order(1)
    lib.cs_see_set(3)
    lib.cs_set_futility(1, 1, 1, 250, 450, -1, -1, 1, 0, 1)
    lib.cs_set_lmr2(1, 3, 3, 750, 2500, 2000, 12000)


def run_cli(*args):
    return json.loads(subprocess.check_output(
        [sys.executable, str(ROOT / "changqing.py"), *args],
        cwd=ROOT, text=True,
    ))


def perft(lib):
    lib.probe_perft.argtypes = [C.c_char_p, C.c_int, C.c_int]
    lib.probe_perft.restype = C.c_longlong
    board, turn = encode(START)
    # Independently checked with Pikafish dev 2023-03-05, UCI go perft 1/2.
    for depth, expected in [(0, 1), (1, 44), (2, 1920)]:
        got = lib.probe_perft(board, turn, depth)
        assert got == expected, (depth, got, expected)
    for f in (MATE, STALEMATE):
        board, turn = encode(f)
        assert lib.probe_perft(board, turn, 1) == 0
    print("PASS: deterministic C perft 1 / 44 / 1920 and terminal positions")


def search_probe(lib):
    lib.probe_terminal.argtypes = [C.c_char_p, C.c_int, C.POINTER(C.c_int)]
    lib.probe_terminal.restype = None
    lib.probe_tt.argtypes = [C.c_char_p, C.c_int, C.POINTER(C.c_int)]
    lib.probe_tt.restype = None
    configure(lib)
    checked = (C.c_int * 3)()
    lib.probe_terminal(*encode(MATE), checked)
    assert list(checked) == [1, 0, -99997], list(checked)
    print("PASS: checked terminal qsearch mate score at ply=3")
    # Both mate and stalemate are losses in xiangqi. The root must reject a move.
    for fen in (MATE, STALEMATE):
        v = run_cli("--smoke", "--fen", fen)
        assert v["move"] is None and v["score"] == -100000, v
    print("PASS: root terminal loss for checkmate and stalemate")
    q = (C.c_int * 3)()
    lib.probe_terminal(*encode(STALEMATE), q)
    assert list(q) == [0, 0, -3055], list(q)
    print("XFAIL (known frozen bug03): non-check recursive qsearch; got", q[2],
          "correct terminal score -99997. NOT a correctness pass.")
    tt = (C.c_int * 5)()
    lib.probe_tt(*encode(TT_POSITION), tt)
    assert list(tt) == [99998, 1, 2, 99998, 99996], list(tt)
    print("PASS: independent cold searches respect mate distance")
    print("XFAIL (known frozen bug02): hot TT ply=3", tt[3],
          "correct cold result", tt[4], ". NOT a correctness pass.")
    print("Known-defect characterization: 2 expected failures; 0 unexpected differences.")


def test_opening_books():
    for filename, fen, move in BOOK_POSITIONS:
        assert json.loads((ENGINE / filename).read_text())["moves"][fen] == move
        enabled = run_cli("--fen", fen, "--nodes", "1000", "--depth", "2")
        assert enabled["opening_book"] and enabled["book_hit"], enabled
        assert enabled["move"] == move and enabled["search_nodes"] == 0, enabled
        for args in [("--smoke",), ("--no-book", "--nodes", "1000", "--depth", "2")]:
            disabled = run_cli("--fen", fen, *args)
            assert not disabled["opening_book"] and not disabled["book_hit"], disabled
            assert disabled["move"] is not None and 0 < disabled["search_nodes"], disabled
            assert disabled["node_budget"] == 1000 and disabled["depth_limit"] == 2, disabled
        print("PASS: enabled book hit and both disabled CLI paths search:", filename)


def main():
    with tempfile.TemporaryDirectory(prefix="cq-ci-") as td:
        out = Path(td) / "probe.so"
        subprocess.run(["gcc", "-O3", "-shared", "-fPIC", "-I", str(ENGINE),
                        "-o", str(out), str(ROOT / "tests/frozen_search_probe.c"),
                        str(ENGINE / "eval_c.c")], check=True)
        lib = C.CDLL(str(out))
        lib.cs_set_real_king(1)
        perft(lib)
        search_probe(lib)
    subprocess.run([sys.executable, str(ROOT / "test_adjudication.py")], cwd=ROOT, check=True)
    v = run_cli("--smoke")
    search_nodes = v.pop("search_nodes")
    assert search_nodes > 0, search_nodes
    assert v == {"network": "nextsp-s7-net.bin", "move": "c0e2", "score": 120,
                 "node_budget": 1000, "depth_limit": 2, "opening_book": False,
                 "book_hit": False}, v
    print("PASS: public entrypoint NNUE smoke", v, "search_nodes", search_nodes)
    test_opening_books()


if __name__ == "__main__":
    main()
