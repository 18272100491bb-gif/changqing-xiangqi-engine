# Changqing Xiangqi Engine

An open-source xiangqi (Chinese chess) engine built from scratch in C and Python, and an attempt to build something xiangqi doesn't have yet: a credible rating scale that humans and engines can share.

Xiangqi has very strong engines and very weak ones. What it doesn't have is a trustworthy way to say "this opponent plays at amateur level 5," so amateurs can't practise against a known level. This project aims to grade one engine across amateur levels 1–9 （业1–业9）, with the calibration done in public — methods, match conditions, and games open for anyone to check. No secretly testing on unwitting players or on other platforms' accounts; a scale nobody can audit isn't a scale.

## Current result

On 2026-12-21 the engine scored **1058 wins, 580 draws, 922 losses over 2560 games** against Pikafish (2023-03-05 release) limited to UCI_Elo 2000, for a point estimate of **2018.5, 95% interval [2006.6, 2030.3]**. That's the first positive record this engine has had against that rung, and this time the interval's lower end sits above 2000 too. The sample combines an initial 640 games (2011.9) with a 1920-game extension on fresh indices under identical conditions (2020.7); the two batches differ by +8.7 points, 95% [-18.6, +36.0], so the first batch wasn't a lucky draw.

| | Games | W | D | L | Rating [95%] |
|---|---|---|---|---|---|
| Overall | 2560 | 1058 | 580 | 922 | 2018.5 [2006.6, 2030.3] |
| As Red | 1280 | 583 | 277 | 420 | 2044.5 [2027.5, 2061.4] |
| As Black | 1280 | 475 | 303 | 502 | 1992.7 [1976.0, 2009.3] |

Black is still the weaker colour by roughly 52 points, and its interval straddles 2000 rather than clearing it.

One caveat matters more than the number: Pikafish's UCI_Elo 2000 is an engine setting, not a human rating. Until real players calibrate these levels in public, this project won't claim any amateur grade for the engine.

### How the match was run

- **Opponent pinned by nodes, not by clock.** Pikafish searched a fixed `go nodes 120000` per move. Clock-based limits made the opponent weaker on slow machines — we measured a roughly 100-point split between cloud pools before pinning nodes, and replays after pinning matched ply for ply.
- **Rules adjudication:** perpetual check and perpetual chase lose, a 240-ply cap, and no draw for long stretches without captures.
- **Paired openings:** 1280 indices in total, each played with colours swapped, across four first moves. The extension used fresh indices rather than reusing the first batch's, and 2557 of the 2560 games are distinct records. Zero missing, truncated, or illegal games. Duplicate copies created when queued shards were moved to idle pools were excluded rather than counted.
- The previous version scored 1918.7 on the identical setup. On the first 640 games, the ones directly paired with that run, this round gained **+93.2 points, paired 95% [+59.6, +126.8]**. That gain belongs jointly to a retrained evaluation network and a search overhaul (a real bug fix in attack detection, futility pruning, and late move reduction with verification). We don't attribute it to search alone, because the network changed in the same round.

## How the engine improves

The working loop is deliberately unglamorous: play matches, mine the lost games for the chess logic that explains the losses, turn those logic problems into engineering tasks, and only then let matches act as the final exam. Toggle experiments without a known logic gap mostly measure noise, and we burned enough compute learning that.

A few rules the project holds itself to:

- **Small samples prove a line works; big samples price it.** Screening runs a few hundred games and reports "can't tell" when the interval is wide, instead of calling a change useless.
- **Tuning sets and acceptance sets stay separate.** Constants get chosen on one set of positions and judged on a locked set nobody touched.
- **The ruler doesn't grow.** Node-pinned Pikafish is the reference, because our own engine changes every round and can't measure itself.
- **Wins, draws, and losses get reported separately,** with intervals, and estimates get labelled as estimates.

Recent diagnosis, as an example: even middlegame positions after development are where this engine actually bleeds. The broad middlegame holds about 42% of moves and 67% of big blunders in our labelled sample, and the count of major pieces across the river predicts blunder rate before the fact. A small trained move-ordering network aimed at quiet moves in exactly those positions is the current line of work.

## What's in here

The search core is C (`csearch.c`, `cboard.c`, `eval_c.c`, `nnue.c`), loaded through `cengine.py`, which also handles the opening books. Evaluation combines a hand-written component with a small neural network (`join15-net.bin` in the current version) that takes threat inputs alongside piece placement. Around the engine there's a lot of match and analysis infrastructure: adjudication, distributed match runners across several CI providers, labelling pipelines, and the dispatch gate that keeps cloud jobs from duplicating or queueing themselves into a corner.

This repository is a working lab notebook as much as a product. Older rounds, experiments, and dead ends are still here because deleting the evidence felt wrong, but it does mean the top level is messy.

## Building and running

You need Python 3 and a C compiler. The loader compiles the shared library itself on first use:

```bash
gcc -O3 -shared -fPIC -o _csearch.so csearch.c eval_c.c -I .
```

Then the engine is a Python object:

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

The exact keyword arguments for the ladder match, including node budget, books, and pruning constants, are recorded in the match manifest on the `ladder/r44-search-ladder2000` branch. Search switches default to off in code so that old fingerprints reproduce exactly; the tested configuration turns them on explicitly, and we'd rather show that honestly than flip defaults without re-verifying.

## Status and honesty

This is a young, single-maintainer project. It has no user base yet, no human calibration, and no claim to be anywhere near full-strength Pikafish. What it has is a public method, reproducible match conditions, and a clear next step: land the ordering network if it survives acceptance testing, then put levels in front of real players and let them tell us what the grades actually are.

## 中文简介

长青象棋引擎，用 C 和 Python 从零写的开源象棋引擎。象棋界有强软也有弱软，唯独没有可信的人机通用档位尺，业余棋手找不到已知水平的对手练棋。这个项目想把一台引擎做成业1到业9的公开档位，校准方法、比赛口径和棋谱全公开，谁都能核，绝不暗测不知情的真人。

2026 年 12 月 21 日，引擎对钉节点的皮卡鱼 2000 档打了 2560 局，1058 胜 580 和 922 负，点估 2018.5 分，95% 区间 [2006.6, 2030.3]，区间下沿这次也在 2000 上面。执红 2044.5，执黑 1992.7，黑方还是短板。皮卡鱼的 2000 档是引擎档位，不是真人段位；没有真人公开校准之前，这个项目不给引擎标业级。

## License

MIT. The engine, the calibration data, and the methods stay public.
