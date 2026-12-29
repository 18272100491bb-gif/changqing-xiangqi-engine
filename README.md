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

**Interpretation:** The 2081.1 ladder rating belongs to cnball-s7. Nextsp-s7 has not undergone a separate ladder evaluation; its measured improvement is the head-to-head result above. Pikafish's UCI_Elo setting is not a human rating, and Changqing has not been calibrated against human players.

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

**Quick-start configuration vs benchmark configuration.** The example above uses the repository's default configuration (join15 network, v2 black book, at most 24 feature dimensions, no see_mode/q_mode). It is not the configuration used in the round-44 matches, and the default settings do not load the nextsp-s7 network. The round-44 competition configuration is recorded in `round44-nextnet/manifest-h2h.json` (NEW arm): nextsp-s7 network, v3 Black opening book, 24 threat features plus 30 offense features, see_mode=3, q_mode=5, and a 6,049,792-node search budget per move. The exact ladder parameters are recorded in the match manifest on the [ladder/r44-search-ladder2000](https://github.com/18272100491bb-gif/changqing-xiangqi-engine/tree/ladder/r44-search-ladder2000) branch. Search switches default to off in the code so that older versions reproduce their recorded behaviour exactly; the measured configuration enables them explicitly.

## Repository guide

| Path | Purpose |
|---|---|
| `csearch.c`, `cboard.c`, `eval_c.c`, `nnue.c` | C search and evaluation core |
| `cengine.py` | Python interface and opening-book management |
| `nextsp-s7-net.bin` | Round 44 selected network |
| `combo-net.bin`, `join15-net.bin`, `small-net2.bin` | Earlier networks |
| `red-book-full.json`, `black-book-v2.json` | Red and Black opening books |
| `engine_v514.py` … `engine_v529.py`, `our_engine.py` | Earlier Python-only engine versions |
| [TRAINING.md](TRAINING.md), [TRAINING.zh-CN.md](TRAINING.zh-CN.md) | Training and acceptance procedures |
| [round44-nextnet/](round44-nextnet/) | Round 44 tallies, manifests and closeout report |
| `ablation-r28/`, `r40_variants/`, `s4-main/`, `s4-cal/`, `stage5-losses/`, `review-data/` | Earlier experimental records |

The repository retains successful and unsuccessful experiments so that the development history and evaluation decisions can be reviewed.

## License

[MIT](LICENSE).
