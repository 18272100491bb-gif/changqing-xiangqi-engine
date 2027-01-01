# Training Process and Implementation

**English** | [简体中文](TRAINING.zh-CN.md)

This document writes down, once and in full, how this engine was trained, how each step is implemented, and where every number comes from. The headline results live in the [README](README.md); this is the method and the ledger. The public Round-44 record is in `round44-nextnet/`: plan, audit summary, training report and head-to-head tallies. Several original inputs and scoring artifacts are not included in this checkout; see the reproducibility limitations in §8.

## 1. Overview: how one round turns

Every round turns in the same order, no skipping:

1. **Play matches**, collect the losses.
2. **Read the lost games** until the chess logic of the losses is clear — which position types, which game phase, which mechanism. Never diagnose from the score.
3. **Translate the chess-logic problems into engineering tasks** — search changes, evaluation changes, new data, opening books.
4. **Small-sample screening**: a few hundred games only judge direction — clearly better, clearly worse, or too close to call. Only a borderline result earns more games.
5. **Head-to-head decision gate**: new version vs. incumbent, every other setting untouched, thresholds written down before the first game. Crossing the line is the only thing that counts.
6. **Ladder as a crash check**: the winner then faces node-pinned Pikafish once, to catch disasters — not as an instrument for measuring the gain.
7. **Report**: what was changed / expected effect / how many games / roughly how long — then the same four lines against what actually happened. A wrong estimate gets owned, not edited.

The score is the final result, not a diagnosis. We tried the reverse order — stack experiments first, invent reasons later. It burns compute and teaches nothing.

## 2. Engine implementation

- **Search core**: C (`csearch.c`, `cboard.c`); the Python layer `cengine.py` loads the shared library and manages opening books and match flow. Alpha-beta search plus quiescence, with futility pruning and verified late-move reductions. Round 44 fixed a real bug: attack detection treated the king as an unlimited-range rook — the king could effectively leave the palace. Until that is fixed, everything else is decoration.
- **Evaluation**: hand-written evaluation plus a small neural network (`nnue.c` loads the `.bin` network files). The network's inputs are not just piece placement — they include **threat relations**: who attacks whom, who covers whom. In xiangqi, much of a position's value is written in its threat graph; that is the core design choice of this evaluation.
- **Opening books**: separate Red and Black books. The pipeline prices every book exit with a strong engine, filters, then verifies that our own engine can actually hold the exit positions. The Black book came first and its gain was verified on the ladder; the Red book followed the same pipeline, probing to ply 20.
- **Adjudication**: perpetual check and perpetual chase lose; a 240-ply cap; long stretches without captures are not called draws. Games are played out — never adjudicated early by engine score (see §6 for why).

## 3. Where the training data comes from

The final network, nextsp-s7, was trained on **self-play games labelled by a strong engine** — not on self-play labelling itself:

- **Generation**: self-play by our own engine in a locked configuration, 250,000 nodes per move, run in waves on CNB cloud compute: 11 waves, 8,800 games (8,744 covered in-file), 363.5 of 384 core-hours.
- **Labelling**: every position was re-priced by Pikafish (2023-03-05) at **depth 16**. The labels are Pikafish's scores, not the self-play engine's. Self-labelling would canonise the engine's own blind spots; self-play only supplies the position distribution.
- **Mixture**: about one quarter **contrast pairs** — for one position, two candidate leaf nodes (a capture leaf and the leaf of Pikafish's recommended move), teaching the net to compare; three quarters **strictly quiet** positions (no captures, no checks), teaching it to price balanced positions. The spec matches the earlier human-game contrast dataset, so the two corpora can be pooled.

## 4. Data audit: the books before the training

Dirty data makes everything downstream worthless. The audit script is `round44-nextnet/prep_selfplay.py`; the rules are hard-coded and the pipeline stops if they fail:

- **Depth assertion**: every label must be depth 16; a shallow label mixed in is a hard error.
- **No mates**: positions that are already mate are excluded from training.
- **Dedup**: positions deduped by canonical FEN (exact plus mirrored); duplicate FENs: 0.
- **Collision check**: checked line by line against 48,015 rows of human-game contrast data and a 577,572-entry blocklist of every acceptance exam set; external collisions: 0. Exam questions must never leak into the training set.
- **Split**: 145,695 training rows, 9,910 held out (contrast pairs and quiet positions held out separately). The holdout never enters training.
- **Zero deletions**: the audit counts and reports (e.g. 245 extreme rows with |cp| > 1200 were kept as-is); it never quietly deletes rows to make the data look cleaner.

Verdict: all checks passed, 0 rows deleted. The historical record refers to `selfplay-audit.json` and `prep-w11.log`; those raw files are not present in this public checkout. The closeout reports 1,244 holdout contrast pairs + 7,422 quiet rows (= 9,910 rows); the training report labels the scored contrast exam as 1,234 pairs. Keep both denominators separately, not as interchangeable counts. The exact ten-pair difference cannot be established without the original scoring input/metadata and analyzer outputs.

## 5. Network architecture and training recipe

Training script: `round44-nextnet/train_nextnet.py` (PyTorch).

- **Architecture**: a sparse-accumulator branch (dual-perspective feature accumulation → 32 → 32 → 1) plus a dense-feature branch, with auxiliary heads (capture / check / move-type / score-gap). The main task fits Pikafish scores converted to win probability with a weighted squared loss; the auxiliary tasks are regularisers that force the net to learn *why*, not just memorise scores.
- **Features**: extracted by the C engine's `cs_threat_feats` — piece placement plus threat relations. Before training, features were verified bit-for-bit against a reference implementation on 500 rows of human data. No match, no training.
- **Recipe discipline**: for nextsp, the incumbent recipe was kept **verbatim; exactly one ingredient was added** — the self-play data. One variable per round, or gains and losses have no owner.
- **Dosage**: self-play training edges at ×2 (about 290k pool rows); human contrast edges stayed at ×5.5. Dosage was set by magnitude: at ×5.5 the self-play edges would have flooded the pool and drowned the older material and the human data. Each data source carries its own learnable **source bias** (self-play / human kept separate) instead of being blended blind.
- **Optimisation**: AdamW, learning rate 2.5e-3 with a schedule, gradient clipping at 5.0; source biases in their own parameter group with a larger learning rate and no weight decay.
- **Seeds**: eight seeds trained on the same recipe (eight GitHub Actions shards in parallel); the candidate is **seed 7, fixed in advance** — never picked by exam results. Picking the best seed on the exam turns the exam into a tuning set. All eight seeds improved on the main exam; that shape — nobody lagging — is the real evidence the new data works.

Exam results (held-out sets, score-error, lower is better): self-play contrast holdout 530.3 → 525.0, an improvement of +5.3 [1.2, 9.4], all eight seeds positive; the guardrail exams (human holdout, extended set, leaf set) did not collapse and mostly improved too. One honest wart: the net systematically underestimates capture-leaf gaps (true mean gap 463, the net says 266). That flaw was not cured this round; what improved is overall pricing accuracy, not ranking (pair accuracy 69.9% → 69.8%, essentially unchanged).

## 6. Acceptance: head-to-head gate, ladder as crash check

Exam gains are not playing strength. Only games decide.

### Head-to-head (the decision gate)

- **Pairing**: new net vs. incumbent net, every other engine setting untouched; both sides at 6,049,792 nodes per move (the slower side's budget is calibrated by NPS ratio into time equivalence — node counts must not flatter the slower net).
- **Opening set**: our engine has no randomness, so naive self-play repeats the same games. The fix: 1,498 unique 12-ply prefixes drawn from 1,916 old ladder games, each priced by Pikafish at 30,000 nodes, keeping the 1,000 with |cp| ≤ 150 (median |cp| 35) as `openings-h2h.json`. Every opening is played with both colours, so colour and opening effects cancel inside each pair.
- **Sequential thresholds, written before the start** (`manifest-h2h.json`): 400 games, ≥ +73 wins / ≤ −15 is futile; 1,200 games, ≥ +24 / ≤ −3; 2,000 games, ≥ +15 / ≤ +1. Crossing the win line means *proven stronger*; crossing the futility line means *proven not stronger*; finishing in between is reported as "unresolved", never as a win. The metric is honestly named time-equivalent self-play Elo — it is not converted into ladder points.
- **No early adjudication**: we tested adjudicating by Pikafish score (|cp| ≥ 800 twice = win) and replayed 80 games: it flipped about a tenth of them. Failing to convert a winning position *is* one of this engine's diseases; adjudication would delete the disease from the exam and report fake strength. Games are played out; the 240-ply cap and the perpetual check/chase rules still apply.
- **Final tally**: 2,000 games, 457 wins, 1,182 draws, 361 losses — **+16.7 Elo, 95% CI [1.5, 31.9]**, clearing the +15 win line by 1.7. A thin win, recorded as one. Every game file was re-tallied from the results branches: 0 duplicates, 0 anomalies.

### Ladder (the crash check)

The preceding cnball-s7 configuration played 384 games against the Pikafish 2000 rung: **2081.1, 95% CI [2049.5, 2112.6]** (Red 2110.3 / Black 2052.9). Same protocol as always: Pikafish pinned to 120,000 nodes per move, never clock-limited — under a clock, Pikafish on a slow machine measured roughly 100 points weaker; that is not noise, that is a different opponent. The ladder only answers "consistent with the head-to-head, or not"; no extra games are bought for it.

For reference, the previous configuration measured 2018.5 [2006.6, 2030.3] over 2,560 games under the identical protocol. The two numbers are different configurations at different sample sizes and are not subtracted to claim a gain; the gain is the head-to-head's +16.7 and the paired comparisons.

## 7. Final ledger and shutdown state

- **Current strongest**: `nextsp-s7-net.bin` (398,260 bytes, sha256 `9e519c21…c67`), now in this repository's root.
- **Self-play ledger**: the training corpus was 8,800 games / 155,605 rows, fully used. After the win, a further 7,200 games / 126,784 rows were collected for the next iteration; collection finished and the data is archived, unused — the textbook for the next network is ready whenever the project restarts.
- **Historical checkpoint**: the project was paused and archived on 2026-12-25. The public restart/pinned branch is a separate frozen competition revision; see the README for the exact commit and manifest. The archive is not proof that every later experiment or deployment is included.
- **Not done**: human calibration for amateur levels 1–9 has not started. Every rating here is an engine rating against Pikafish, not a human rating; until real players calibrate it, this engine carries no amateur grade.

## 8. Reproducing / continuing the training

1. Building the engine: see [Building and running](README.md#building-and-running), including the separate pinned nextsp smoke.
2. Data pipeline: `round44-nextnet/prep_selfplay.py` (audit + features); input is a self-play `dataset.jsonl.gz`; the spec is §3 above.
3. Training: `round44-nextnet/train_nextnet.py`; recipe and dosage in §5; the candidate seed is fixed at 7.
4. Acceptance: `round44-nextnet/manifest-h2h.json` holds the thresholds verbatim, `openings-h2h.json` is the opening set, `final-2000-tally.json` is the final stage-by-stage tally.
5. Dispatch discipline: every cloud match / labelling / training job is registered, ticket-checked, and deduplicated. The public pinned revision contains `dispatch_guard.py`; `dispatch.py` is referenced by historical records but not present here.
6. **Reproduction limits**: `pool_spec.py`, `cnb-features.npz`, `selfplay-features.npz`, `initiative-X.npz`, the earlier feature bundles, `spho-meta.json`, original scoring scripts/results/predictions and audit logs are not present in this checkout. These are required for a complete training/exam reproduction; do not fabricate replacements. See [inventory](docs/REPOSITORY_LAYOUT.md).
