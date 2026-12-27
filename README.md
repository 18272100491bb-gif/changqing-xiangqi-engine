# Changqing Xiangqi Engine

**English** | [简体中文](README.zh-CN.md)

Honestly, I'm not trying to build a stronger xiangqi engine than the ones that already exist.

Pikafish is right there, and I'll probably never beat it at full strength. What's actually missing is something else. Say you play at amateur level 5 and you want an opponent who's about level 5, or half a grade better, so you can train properly. You can't find one you can trust. You either get steamrolled by a strong engine and learn nothing, or you beat up on a weak one that hangs pieces, and you still have no idea whether you've improved.

So the plan is to grade my own engine across amateur levels 1–9 （业1–业9）, put those levels on a public website, and invite real players to play them and tell me how they felt — too easy, too hard, about right — until each grade actually means something. The games pile up into reviews and practice material, the practice brings in more games, and the calibration keeps getting sharper. I call that a learning network. The name sounds grander than the thing itself, which is really just players, honest levels, and feedback improving each other in the open.

Let me be upfront, though: there's no website yet and there are no players yet. This repository is the engine and the results I've measured game by game. I'd rather get the ground floor right before I invite anyone in. And the calibration has to happen in public, methods and games open for anyone to check. A scale built by secretly testing people who don't know they're playing an engine isn't a scale I'd trust, so I won't ask you to.

## Where the engine stands

On 2026-12-21 it finished **2560 games against Pikafish (2023-03-05) limited to UCI_Elo 2000: 1058 wins, 580 draws, 922 losses, for 2018.5 with a 95% interval of [2006.6, 2030.3]**.

That's its first positive record against that rung, and the lower end of the interval clears 2000 too, so this isn't me picking a flattering point estimate. I ran 640 games first (2011.9), didn't trust that it wasn't luck, and added 1920 more on fresh indices under identical conditions (2020.7). The two batches sit 8.7 points apart. The first one wasn't a lucky draw.

| | Games | W | D | L | Rating [95%] |
|---|---|---|---|---|---|
| Overall | 2560 | 1058 | 580 | 922 | 2018.5 [2006.6, 2030.3] |
| As Red | 1280 | 583 | 277 | 420 | 2044.5 [2027.5, 2061.4] |
| As Black | 1280 | 475 | 303 | 502 | 1992.7 [1976.0, 2009.3] |

Black is still the weak colour by about 52 points, and its interval straddles 2000 instead of clearing it. I know. That's on the list.

### The final round (2026-12-25): where it actually stopped

The 2018.5 above was the previous configuration. The engine's last round replaced its evaluation network with one trained on audited self-play data labelled by Pikafish (the full method is written up in [TRAINING.md](TRAINING.md)), and the new net had to earn its place in games, not on exam scores:

- **Head-to-head, new net vs. old net, 2000 games:** 457 wins, 1182 draws, 361 losses — **+16.7 Elo, 95% CI [1.5, 31.9]**, clearing the win line of +15 that was written down before the match started. A thin win, recorded as one.
- **Ladder check, same pinned-node protocol, 384 games:** **2081.1, 95% CI [2049.5, 2112.6]** (Red 2110.3 / Black 2052.9). Different configuration and a different sample size from the 2560-game run above, so the two numbers are not subtracted to claim a gain — the gain is the head-to-head's +16.7.

On 2026-12-25 the project was stopped and archived as planned, at this state. A further 7,200 self-play games (126,784 labelled rows) for the next network were collected, audited and archived unused. The current network in this repo is `nextsp-s7-net.bin`.

One thing matters more than the number, so don't let 2018.5 fool you: Pikafish's 2000 rung is an engine setting, not a human rating, and definitely not "amateur 8." Until real players calibrate these levels, I won't put a human grade on this engine. That would just be making it up.

### How the match was run, in case you're wondering whether I cherry-picked

- **The opponent was pinned by nodes, not by clock.** Pikafish searched a fixed `go nodes 120000` every move. Clock limits made it noticeably weaker on slow machines — I measured roughly a 100-point split between cloud pools before I caught it. That isn't noise, that's a different opponent. After pinning, replays matched ply for ply, which is when I started trusting the number.
- **Adjudication:** perpetual check and perpetual chase lose, a 240-ply cap, and long stretches without captures don't get called draws.
- **Paired openings:** 1280 indices, each played with colours swapped, across four first moves. The extension used fresh indices instead of reusing old ones. 2557 of the 2560 games are distinct; zero missing, truncated, or illegal. When queued shards got moved to idle pools and produced duplicate copies, I excluded the copies rather than counting them.
- The previous version scored 1918.7 on the identical setup. On the 640 games directly paired with that run, this round gained **+93.2 points, paired 95% [+59.6, +126.8]**. But let me split that bill honestly: the evaluation network and the search changed in the same round. The search work included fixing a real bug where attack detection treated the king as an unlimited-range rook — the king could effectively leave the palace, which is as bad as it sounds — plus futility pruning and late move reduction with verification. The 93 points belong to both changes together, and I won't hand them all to search.

## How this engine actually got better

I took the long way first. Toggle experiments, mostly: flip this switch, nudge that constant, run a few thousand games, stare at the score. The score moved around and I couldn't tell you why. I burned a lot of compute learning very little.

The loop that works is duller and it goes in a specific order. Play matches, then sit with the lost games until I understand what chess logic explains the losses, turn those logic problems into engineering tasks, and only let matches back in at the end as the final exam. The score is a result, not a diagnosis. Get that order backwards and nothing really moves.

A few rules I hold myself to now:

- Small samples prove a line can work; big samples price it. When a few hundred games leave the interval too wide, I say "can't tell yet" instead of calling a change useless.
- Tuning sets and acceptance sets stay separate and locked. Writing your own exam and then taking it isn't measurement.
- The ruler doesn't get to grow. Node-pinned Pikafish is the reference because my engine changes every round, and an engine can't measure itself.
- Wins, draws, and losses get reported separately, with intervals. Estimates get labelled as estimates.

A recent example, because it shows the loop better than any slogan. In our labelled sample the broad middlegame — developed pieces, not yet simplified — holds about 42% of moves and 67% of the big blunders, and counting major pieces across the river predicts the blunder rate before the fact. I trained a small move-ordering network aimed at exactly those positions. It won its offline pilot comfortably and then fell flat in real search, because history and killers learn most of what the net knew within seconds, and they learn the more useful version of it. So I kept the diagnosis, which is real, and dropped the fix. I don't argue with sunk costs.

## What's in here

The search core is C (`csearch.c`, `cboard.c`, `eval_c.c`, `nnue.c`), loaded through `cengine.py`, which also handles the opening books. Evaluation is part hand-written, part a small neural network (`nextsp-s7-net.bin` right now) that sees threat relations alongside piece placement — who's attacking whom matters a lot to how this engine reads a position. How that network was trained — data, audit, recipe, and the acceptance gates — is written up in full in [TRAINING.md](TRAINING.md), with the final round's raw records under `round44-nextnet/`.

Around it there's a pile of working infrastructure: adjudication, match runners spread across several CI providers, labelling pipelines, and a dispatch gate that stops cloud jobs from duplicating themselves or all queueing into one pool while the others sit idle. Every piece of that exists because something went wrong first. A match once sat in a queue for four hours while I reported it as running. I don't plan to repeat that.

Fair warning: this is a lab notebook more than a polished product. Old rounds, failed experiments, and dead ends are all still here, so the top level is messy. Deleting the evidence felt wrong.

## If you want to run it

You'll need Python 3 and a C compiler. The loader builds the shared library itself on first use, or you can do it by hand:

```bash
gcc -O3 -shared -fPIC -o _csearch.so csearch.c eval_c.c -I .
```

Then it's just a Python object:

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

The exact parameters from the ladder match live in the manifest on the `ladder/r44-search-ladder2000` branch. Search switches default to off in code so old fingerprints still reproduce exactly; the tested configuration turns them on explicitly. I won't quietly flip defaults I haven't re-verified, and I'd rather say so here than let you find out the hard way.

## Where things are, and where I want this to go

### Right now, without the sales pitch

- The engine is real and it's measured: the final configuration stands at 2081.1 over 384 games against that pinned 2000 rung, after winning its head-to-head against the previous net (+16.7 over 2000 games); the earlier configuration measured 2018.5 over 2560 games, conditions above. Black still trails Red, and most of the remaining blunders live in the middlegame. The project is archived at this state as of 2026-12-25.
- Public calibration hasn't started at all. Nobody human has been measured against this engine in an organised way, so there are no grade labels, and I won't invent a few to look further along.
- No website, no users, one maintainer. It's nowhere near full-strength Pikafish and I know it.

### The stages ahead

Stages, not promised dates. Each one has to earn the next, or this turns into an abandoned roadmap with confident wording.

1. **Keep making the engine stronger.** Loss analysis first, targeted fixes, matches as the exam. A learning network on top of a weak or badly measured engine wouldn't teach anyone much.
2. **Draft the nine levels.** Limit the engine in controlled ways and space the rungs evenly on my own ruler first. At that point they're internal rungs and I'll label them that way, plainly.
3. **Put it on a public website.** You pick a level, you play, and afterwards you get a review in plain language: where the game actually turned, which moves really cost you, what to work on next. A column of scores isn't a review.
4. **Invite players in public.** Different levels, honest feedback, your own reported grade. Your consent and your own words are the data. I'm not scraping anything from anywhere else.
5. **Calibrate against the human games.** Once enough consented games exist, fit the rungs to real amateur grades and publish the fit, including the parts we're unsure about. Only then does a level get to call itself 业5.
6. **Build the learning side properly.** Reviews, common mistakes collected by level, practice positions drawn from what players at each grade actually get wrong. What trips up a level 4 player and what trips up a level 7 player aren't the same thing, so the exercises shouldn't be either.

### Lines I won't cross

- **No secret testing.** I won't put this engine on 天天象棋 or any other platform's accounts, and I won't measure people who don't know they're playing software. People have suggested the small-scale, nobody-will-notice version of this. I said no. A scale you have to build in secret isn't one anybody should trust.
- **Pikafish's 2000 rung isn't a human rating.** 2018.5 says where I stand against that setting. Nothing more, so please don't stretch it.
- **No amateur grades before human calibration.** Internal rungs stay called internal rungs.
- **Methods and games stay public.** Conditions, rules, intervals, dead ends included. If you think I've got something wrong, come and show me.
- **This isn't commercial.** MIT engine, open calibration data and methods. I want the scale to exist; I'm not trying to sell it.

The learning network gets built on numbers players can trust. Shouting about it before those numbers stand up would just be lying to myself first.

## License

MIT. The engine, the calibration data, and the methods all stay public.
