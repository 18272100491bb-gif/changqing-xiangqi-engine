# Changqing Xiangqi Engine

**English** | [简体中文](README.zh-CN.md)

Changqing is an open-source xiangqi (Chinese chess) engine that combines a C search and evaluation core with neural-network evaluation and a Python interface. The project develops and evaluates engine improvements through self-play, controlled matches against Pikafish, and documented training and acceptance procedures.

## Architecture

- **Search and board representation:** `csearch.c`, `cboard.c`
- **Hybrid evaluation:** `eval_c.c`, `nnue.c` combine handcrafted evaluation terms with a compact neural network using piece placement and threat relations (which pieces attack which).
- **Python interface and opening books:** `cengine.py` loads the C core and manages the opening books.

## Benchmark results

The external reference opponent is Pikafish (2023-03-05), configured with `UCI_Elo=2000` and a fixed budget of 120,000 nodes per move (`go nodes 120000`), rather than a time limit. Games are adjudicated as losses for perpetual check or perpetual chase and capped at 240 plies.

### Previous configuration: 2,560 games vs Pikafish

Tested on 2026-12-21 in two batches of 640 and 1,920 games under identical conditions, using 1,280 paired opening indices with colours swapped.

| Side | Games | Wins | Draws | Losses | Rating (95% CI) |
|---|---:|---:|---:|---:|---:|
| Overall | 2,560 | 1,058 | 580 | 922 | 2018.5 [2006.6, 2030.3] |
| Red | 1,280 | 583 | 277 | 420 | 2044.5 [2027.5, 2061.4] |
| Black | 1,280 | 475 | 303 | 502 | 1992.7 [1976.0, 2009.3] |

### Round 44: ladder evaluation of cnball-s7

Under the same fixed-node protocol against Pikafish, `cnball-s7` achieved an estimated rating of **2081.1 (95% CI [2049.5, 2112.6])** over 384 games. Its estimated ratings as Red and Black were 2110.3 and 2052.9, respectively.

### Round 44: nextsp-s7 vs cnball-s7

The selected network, `nextsp-s7-net.bin`, was tested against the previous candidate, `cnball-s7-net.bin`, over 2,000 games, with both sides limited to 6,049,792 nodes per move.

| Wins | Draws | Losses | Relative Elo (95% CI) |
|---:|---:|---:|---:|
| 457 | 1,182 | 361 | **+16.7 [1.5, 31.9]** |

The point estimate exceeded the pre-registered +15 Elo acceptance threshold; the confidence interval does not establish that the improvement is at least +15 Elo.

**Interpretation:** The 2081.1 ladder rating belongs to cnball-s7. Do not assign that rating to nextsp-s7; the head-to-head above is the result retained in this public Round-44 report. The separate nextsp ladder manifest is linked below; a public final tally is not included in this snapshot. Pikafish's UCI_Elo setting is not a human rating, and Changqing has not been calibrated against human players.

## Round 44 selected network

`nextsp-s7-net.bin` is a sparse-accumulator network with a dense branch and auxiliary heads.

- Training source: 8,800 self-play games labelled by Pikafish at depth 16.
- Dataset: 155,605 rows (145,695 training / 9,910 holdout), approximately one quarter contrast pairs and three quarters quiet positions.
- Selection: eight training seeds; seed 7 was selected through a pre-registered holdout evaluation and the head-to-head match above.
- Additional data: 7,200 self-play games (126,784 rows), generated afterwards and retained unused.
- SHA-256: `9e519c21192d28a891fe364d0db5fe556e3143e291a066b7b9b31a5faac20c67`.

See [TRAINING.md](TRAINING.md) for the data, audit procedures, training recipe and acceptance gates. Round 44 raw results and manifests are retained in [round44-nextnet/](round44-nextnet/).

## Building and running

Requirements: Python 3 and a C compiler. The loader builds the shared library on first use; it can also be built manually:

```bash
gcc -O3 -shared -fPIC -o _csearch.so csearch.c eval_c.c -I .
```

### Default runnable nextsp-s7 entrypoint

From the repository root:

```bash
python changqing.py --smoke
# Normal execution uses the public competition manifest NEW parameters (6,049,792-node cap):
python changqing.py
```

The launcher uses the isolated `engine/` directory and verifies SHA-256 for the public pinned runtime files before loading. Use `--fen`, `--nodes`, `--depth`, or `--no-book` for explicit diagnostics, not competition ratings. `--smoke` and `--no-book` disable all three book flags (built-in red, deep red, deep black). CLI JSON distinguishes books enabled (`opening_book`) from a real book hit (`book_hit`) and reports actual `search_nodes`. The legacy root `cengine.py` API and implementation remain available unchanged; they are not mixed with the default launcher.

### Smoke-test the historical API on master

```python
import cengine
engine = cengine.Engine(depth=2, use_book=False, node_budget=1000)
board, turn = cengine.parse_fen(cengine.START_FEN)
move, score = engine.best_move(board, turn, max_nodes=1000)
assert move in cengine.legal_moves(board, turn)
print(cengine.move_to_uci(move), score)
```

This smoke test exercises the historical join15 configuration, not competition strength. The return value is a `(move, score)` tuple; terminal positions may return `(None, score)`.

### Run the public frozen nextsp-s7 competition build

The historical root C core cannot load the full competition configuration. Use the public pinned commit in a detached worktree rather than mixing files from different revisions. From the repository root:

```bash
git worktree add --detach ../changqing-pinned 79ac014af2820b21e74e7fabcd63abe7d990607b
cd ../changqing-pinned
python - <<'PYCODE'
import json
import cengine
from pathlib import Path
kwargs = json.loads(Path("match_manifest_h2h.json").read_text())["arms"]["NEW"]["kwargs"]
# Fast smoke only: 1000 nodes, depth 2, no opening book.
kwargs.update(depth=2, node_budget=1000, use_book=False, red_book=False, black_book=False)
engine = cengine.Engine(**kwargs)
board, turn = cengine.parse_fen(cengine.START_FEN)
move, score = engine.best_move(board, turn, max_nodes=1000)
assert move in cengine.legal_moves(board, turn)
print(cengine.move_to_uci(move), score)
PYCODE
```

Competition uses the exact frozen manifest (6,049,792 nodes per move, v3 Black book, 24+30 dense features, `see_mode=3`, `q_mode=5`), not these smoke overrides. See the [pinned revision](https://github.com/18272100491bb-gif/changqing-xiangqi-engine/tree/79ac014af2820b21e74e7fabcd63abe7d990607b) for `pinned-lock.json` and `run_pinned.py`, and the [nextsp 1536-game ladder branch](https://github.com/18272100491bb-gif/changqing-xiangqi-engine/tree/ladder/r45-nextsp-ladder1536) for its manifest. The public repository is not a complete training dataset, evaluation artifact bundle, or dispatch environment.

The repository cleanup is staged: [migration inventory and acceptance boundaries](docs/REPOSITORY_LAYOUT.md) and the [actual relocation map](docs/repository-moves.tsv) distinguish planned and executed moves.

## Repository guide

| Path | Purpose |
|---|---|
| `changqing.py`, `engine/` | Default nextsp-s7 entrypoint and public frozen runtime |
| `csearch.c`, `cboard.c`, `eval_c.c`, `nnue.c` | Historical C search and evaluation core |
| `cengine.py` | Python interface and opening-book management |
| `nextsp-s7-net.bin` | Round 44 selected network |
| `combo-net.bin`, `join15-net.bin`, `small-net2.bin` | Earlier networks |
| `red-book-full.json`, `black-book-v2.json` | Red and Black opening books |
| [archive/legacy-root/](archive/legacy-root/) and retained root dependencies | Historical Python engines and experiment scripts/results; original paths in relocation map |
| [TRAINING.md](TRAINING.md), [TRAINING.zh-CN.md](TRAINING.zh-CN.md) | Training and acceptance procedures |
| [round44-nextnet/](round44-nextnet/) | Round 44 tallies, manifests and closeout report |
| `ablation-r28/`, `r40_variants/`, `s4-main/`, `s4-cal/`, `stage5-losses/`, `review-data/` | Earlier experimental records |

The repository retains successful and unsuccessful experiments so that the development history and evaluation decisions can be reviewed.

## Minimal regression checks

Run `python3 tests/ci_smoke.py` on Linux with GCC. It compiles the public pinned runtime, checks deterministic perft, terminal and TT paths, adjudication and the nextsp smoke. The two known frozen search defects are explicit expected failures, not passes; see [CI and expectations](docs/CI.md).

## License

[MIT](LICENSE).
