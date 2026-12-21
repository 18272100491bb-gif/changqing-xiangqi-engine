# Changqing Xiangqi Engine

This project is building a xiangqi learning network — a place where amateur players can practise against opponents of a known level, review their games, and actually see themselves improve. The engine in this repository is the foundation for that, not the point by itself. A strong engine on its own doesn't teach anyone anything. What players need is a ladder they can trust.

Right now xiangqi doesn't have one. The game has very strong engines and very weak ones, but no credible way to say "this opponent plays at amateur level 5," so a player who wants to train can't find the right opponent or tell whether a month of practice moved them at all. Our aim is to grade one engine across amateur levels 1–9 （业1–业9）, then put those levels on a public website where players try them, report their results, and help calibrate what each grade really means. Their games and feedback feed back into the scale and the training material. That's the network: players, levels, reviews, and calibration improving each other in the open.

The calibration has to be public or it isn't worth much — methods, match conditions, and games open for anyone to check. No secretly testing on unwitting players or on other platforms' accounts; a scale nobody can audit isn't a scale.

To be clear about where things stand: the engine exists and its results are below. The website and the player network don't exist yet. This repository is us building the ground floor properly before inviting anyone in.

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

Recent diagnosis, as an example: even middlegame positions after development are where this engine actually bleeds. The broad middlegame holds about 42% of moves and 67% of big blunders in our labelled sample, and the count of major pieces across the river predicts blunder rate before the fact. A small trained move-ordering network aimed at those positions won its offline pilot and then failed the online gate, because history and killers already teach the search most of what the net knew. We kept the diagnosis and dropped the fix, which is how this project is supposed to work.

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

## Where we are, and where this goes

### Right now

- The engine is real and measured: **2018.5 [2006.6, 2030.3] over 2560 games** against node-pinned Pikafish's 2000 rung, with the full match conditions above. Black still trails Red by about 52 points, and the middlegame is where most of the remaining blunders live.
- Public calibration hasn't started. No human player has been measured against this engine in any organised way, so there are no human grade labels yet, and we won't invent any.
- There's no website and no user base. This is a young, single-maintainer project, and it isn't anywhere near full-strength Pikafish.

### The stages ahead

These are stages, not promised dates. Each one has to earn the next.

1. **Keep strengthening the engine.** Loss analysis first, then targeted fixes, then matches as the final exam. A learning network built on a weak or badly measured engine wouldn't teach anyone much.
2. **Draft the amateur 1–9 levels.** Limit the engine in controlled ways and space the levels evenly on our own ruler first. At this stage they're internal rungs, not human grades, and they'll be labelled that way.
3. **Put the engine on a public website.** Players pick a level, play it, and get a review of their game — where the position turned, which moves actually cost them, what to work on next.
4. **Invite players in public.** Through the website and open invitations, we want real amateurs at different levels to try the rungs and report how they felt: too easy, too hard, about right. Their consent and their own reported grades are the input, not data scraped from somewhere else.
5. **Calibrate against human games.** As consented games accumulate, fit the rungs to real amateur grades and publish the fit, including where it's uncertain. Only after this does a level get to call itself 业5.
6. **Grow the learning side.** Reviews, common-mistake collections by level, and practice positions drawn from what players at each grade actually get wrong. The calibration makes the teaching honest; the teaching brings in more games; the games sharpen the calibration.

### Boundaries we won't cross

- **No secret testing.** We won't test the engine on 天天象棋 or any other platform's accounts, and we won't measure players who don't know they're playing an engine. A scale that has to be built in secret isn't one anyone should trust.
- **Pikafish's 2000 rung is not a human rating.** It's an engine setting. Our 2018.5 says where we stand against that setting, nothing more.
- **No amateur grade labels before human calibration.** Internal rungs stay labelled as internal until real players anchor them.
- **Methods and games stay public and checkable.** Match conditions, adjudication rules, intervals, and the dead ends too.
- **This isn't commercial.** The engine is MIT, and the calibration data and methods stay open.

The learning network gets built on top of numbers players can trust, not before them.

## 中文简介

这个项目在打造一个学棋网络，让业余棋友能找到已知水平的对手练棋、复盘自己的棋、看得见自己进步。仓库里的引擎是这件事的地基，不是目的本身。引擎再强，单独摆在那儿也教不了人，棋友真正缺的是一把可信的尺子。

象棋界有强软也有弱软，唯独没人能可信地说"这个对手是业5水平"。我们想把一台引擎做成业1到业9的公开档位，再挂到网站上，请棋友来试、回报结果，一起把每个档位校准准。棋谱和反馈再喂回档位和训练材料，棋友、档位、复盘、校准互相推着走，这就是学棋网络的意思。校准方法、比赛口径和棋谱全公开，谁都能核，绝不暗测不知情的真人。

现状说清：引擎有了，结果在下面；网站和棋友网络还没建。这个仓库是我们在请人进来之前，先把地基打正。

2026 年 12 月 21 日，引擎对钉节点的皮卡鱼 2000 档打了 2560 局，1058 胜 580 和 922 负，点估 2018.5 分，95% 区间 [2006.6, 2030.3]，区间下沿这次也在 2000 上面。执红 2044.5，执黑 1992.7，黑方还是短板。

**目前到哪儿了。**引擎量过了，口径在上面英文部分写全了。公开校准还没开始，真人还没被有组织地测过，所以现在没有真人档位标签，也没网站、没用户。这是年轻的单人维护项目，离满血皮卡鱼还远。

**后期怎么开展，写的是阶段不是承诺日期，每一步得挣出下一步。**

1. 引擎继续涨。先挖败局、再定向修复、比赛当最后验收。地基弱，学棋网络也教不了什么。
2. 先划业1到业9的内部档位，在咱自己的尺子上把间距拉匀。这阶段它们只是内部档，不是真人段位，标签也这么写。
3. 引擎挂上公开网站。棋友选档下棋，下完拿到复盘：局面在哪儿转的、哪几手真亏了分、下一步练什么。
4. 公开邀请棋友来试并回报结果。太简单、太难、还是差不多，棋友自己报的段位和同意才是输入，不从别处扒数据。
5. 拿真人棋谱校准。同意参与的棋局攒够了，把档位拟合到真业余段位上，拟合结果连不确定处一起公开。过了这一步，一个档位才配叫业5。
6. 把学棋那侧做起来。复盘、按档位整理的常见错着、从各段棋友真错的地方抽的练习局面。校准让教学诚实，教学带来更多棋局，棋局再把校准磨准。

**边界标死。**

- 不暗测。不拿引擎去天天象棋或任何平台的账号上测，也不测不知道自己在跟引擎下棋的人。得偷着建的尺子，没人该信。
- 皮卡鱼的 2000 档是引擎档位，不是真人段位。2018.5 只说明咱对那个档位站哪儿。
- 没真人校准前不标业级，内部档就叫内部档。
- 方法和棋谱公开可核，死胡同也留着。
- 非商业。引擎 MIT，校准数据和方法都保持公开。

## License

MIT. The engine, the calibration data, and the methods stay public.
