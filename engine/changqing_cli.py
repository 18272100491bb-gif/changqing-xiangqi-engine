#!/usr/bin/env python3
"""Run the public frozen nextsp-s7 engine, not a mixed historical checkout."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def load_profile():
    """Use only the public pinned manifest and exact runtime files."""
    lock = json.loads((ROOT / "PUBLIC-PINNED-RUNTIME.json").read_text(encoding="utf-8"))
    for name, meta in lock["files"].items():
        path = ROOT / name
        if not path.is_file():
            raise FileNotFoundError(f"Missing public pinned runtime file: {name}; restore from {lock['public_commit']}")
        if hashlib.sha256(path.read_bytes()).hexdigest() != meta["sha256"]:
            raise ValueError(f"Public pinned runtime hash mismatch: {name}; refusing to load mixed revisions")
    manifest = json.loads((ROOT / lock["reference_manifest"]).read_text(encoding="utf-8"))
    return dict(manifest["arms"]["NEW"]["kwargs"])

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fen", help="Xiangqi FEN (default: starting position)")
    parser.add_argument("--nodes", type=int, help="Override the manifest node cap")
    parser.add_argument("--depth", type=int, help="Override the manifest search depth")
    parser.add_argument("--no-book", action="store_true", help="Disable opening books")
    parser.add_argument("--smoke", action="store_true", help="Depth 2, 1000 nodes, no opening book")
    args = parser.parse_args()
    if args.smoke and (args.nodes is not None or args.depth is not None):
        parser.error("--smoke cannot be combined with --nodes or --depth")
    if args.nodes is not None and args.nodes <= 0:
        parser.error("--nodes must be positive")
    if args.depth is not None and args.depth <= 0:
        parser.error("--depth must be positive")
    try:
        kwargs = load_profile()
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(2, f"Cannot load public nextsp-s7 runtime: {exc}\n")
    if args.smoke:
        kwargs.update(depth=2, node_budget=1000)
    else:
        if args.nodes is not None:
            kwargs["node_budget"] = args.nodes
        if args.depth is not None:
            kwargs["depth"] = args.depth
    if args.no_book or args.smoke:
        # The three flags are independent in the pinned C/Python runtime.
        kwargs.update(use_book=False, red_book=False, black_book=False)
    # This script executes in the pinned runtime directory, isolated from the legacy
    # root import path by the launcher. The C loader builds its own shared library.
    import cengine
    engine = cengine.Engine(**kwargs)
    board, turn = cengine.parse_fen(args.fen or cengine.START_FEN)
    move, score = engine.best_move(board, turn, max_nodes=kwargs["node_budget"])
    if move is not None and move not in cengine.legal_moves(board, turn):
        raise RuntimeError("Engine returned an illegal move")
    opening_book = any(kwargs[name] for name in ("use_book", "red_book", "black_book"))
    book_hit = bool(engine.last_stats["book"])
    if not opening_book and book_hit:
        raise RuntimeError("Opening book hit despite all books being disabled")
    print(json.dumps({"network": kwargs["nnue_weights"],
                      "move": cengine.move_to_uci(move) if move is not None else None,
                      "score": score, "node_budget": kwargs["node_budget"],
                      "depth_limit": kwargs["depth"], "opening_book": opening_book,
                      "book_hit": book_hit, "search_nodes": engine.last_stats["nodes"]}))

if __name__ == "__main__":
    main()
