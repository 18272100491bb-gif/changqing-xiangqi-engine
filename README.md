# Changqing Xiangqi Engine

**English** | [简体中文](README.zh-CN.md)

A xiangqi (Chinese chess) engine. The search core is written in C (`csearch.c`, `cboard.c`, `eval_c.c`, `nnue.c`) and loaded from Python through `cengine.py`, which also handles the opening books. Evaluation combines hand-written terms with a small neural network that takes piece placement and threat relations (which pieces attack which) as input.

Development stopped on 2026-12-25 and the project is archived in this state.

## Measured results

The reference opponent for all measurements below is Pikafish (2023-03-05). In every run the opponent was pinned by node count (`go nodes 120000` per move), not by clock. Adjudication: perpetual check and perpetual chase lose; games are capped at 240 plies.

**Previous configuration — 2,560 games vs Pikafish at UCI_Elo 2000** (2026-12-21; two batches of 640 and 1,920 games under identical conditions, 1,280 paired opening indices with colours swapped):

| | Games | W | D | L | Rating [95%] |
|---|---|---|---|---|---|
| Overall | 2560 | 1058 | 580 | 922 | 2018.5 [2006.6, 2030.3] |
| As Red | 1280 | 583 | 277 | 420 | 2044.5 [2027.5, 2061.4] |
| As Black | 1280 | 475 | 303 | 502 | 1992.7 [1976.0, 2009.3] |

**Final network selection — head-to-head, 2,000 games:** the final network `nextsp-s7-net.bin` played the previous candidate network `cnball-s7-net.bin` at 6,049,792 nodes per move on both sides: 457 wins, 1182 draws, 361 losses, **+16.7 Elo, 95% CI [1.5, 31.9]**. The win line of +15 Elo was fixed before the match.

**cnball-s7 ladder check — 384 games:** under the same pinned-node protocol against Pikafish at UCI_Elo 2000, `cnball-s7` scored **2081.1, 95% CI [2049.5, 2112.6]** (as Red 2110.3, as Black 2052.9). This is cnball-s7's result. `nextsp-s7` has no ladder measurement; its only measured result is the head-to-head above.

Note: Pikafish's UCI_Elo 2000 is an engine setting, not a human rating. No human calibration has been performed for this engine, and no amateur grade labels are assigned to it.

## The final network

`nextsp-s7-net.bin` (SHA-256 `9e519c21192d28a891fe364d0db5fe556e3143e291a066b7b9b31a5faac20c67`) is a sparse-accumulator network with a dense branch and auxiliary heads, trained on self-play data labelled by Pikafish at depth 16: 8,800 games, 155,605 rows (145,695 training / 9,910 holdout), roughly one quarter contrast pairs and three quarters quiet positions. Eight seeds were trained; seed 7 was selected by a pre-registered holdout exam and then confirmed by the head-to-head above. A further 7,200 self-play games (126,784 rows) were generated afterwards and archived unused.

Data, audit procedure, training recipe and acceptance gates are documented in [TRAINING.md](TRAINING.md).

## Repository contents

- `csearch.c`, `cboard.c`, `eval_c.c`, `nnue.c` — the C search and evaluation core
- `cengine.py` — Python loader for the C core; handles opening books
- `nextsp-s7-net.bin` — the final network; `combo-net.bin`, `join15-net.bin`, `small-net2.bin` are earlier networks
- `red-book-full.json`, `black-book-v2.json` — opening books for Red and Black
- `engine_v514.py` … `engine_v529.py`, `our_engine.py` — earlier pure-Python engine versions
- `TRAINING.md`, `TRAINING.zh-CN.md` — how the final network was trained and accepted
- `round44-nextnet/` — the final round's raw records (tallies, manifests, closeout report)
- `ablation-r28/`, `r40_variants/`, `s4-main/`, `s4-cal/`, `stage5-losses/`, `review-data/` — records of earlier rounds and experiments
- `LICENSE` — MIT license

The repository keeps the records of all rounds, including failed experiments. The top level is correspondingly large.

## Building and running

Requirements: Python 3 and a C compiler. The loader builds the shared library on first use; it can also be built manually:

```bash
gcc -O3 -shared -fPIC -o _csearch.so csearch.c eval_c.c -I .
```

Usage:

```python
import cengine

engine = cengine.Engine(
    real_king=1,
    futility=True,
    fut_margin1=250,
    fut_margin2=450,
    fut_lmp1=-1,
    fut_lmp2=-1,
    fut_ex_pressure=0,
    lmr2=True,
)
board, turn = cengine.parse_fen(cengine.START_FEN)
move = engine.best_move(board, turn)
```

The example above uses the repository's default configuration (join15 network, v2 black book, at most 24 feature dimensions, no see_mode/q_mode). It is not the configuration used in the round-44 matches, and the default settings do not load the nextsp-s7 network. The round-44 competition configuration is recorded in `round44-nextnet/manifest-h2h.json` (NEW arm): nextsp-s7 network, v3 opening book, 24 threat features plus 30 offense features, see_mode=3, q_mode=5, and a 6,049,792-node search budget per move. The exact parameters used in the ladder matches are recorded in the match manifest on the `ladder/r44-search-ladder2000` branch. Search switches default to off in the code so that older versions reproduce their recorded behaviour exactly; the measured configuration enables them explicitly.

## License

MIT.
