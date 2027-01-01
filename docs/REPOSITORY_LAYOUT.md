# Repository cleanup: staged migration / 仓库分阶段规整

This is a reviewable **stage A** plan, not an implemented move. 初始公开 master `fa588f2405e310d6cc4e5a5143ff10b59abc5727`，冻结参赛版 `79ac014af2820b21e74e7fabcd63abe7d990607b`。两者由公开仓读取；不得重写基线、改变权重或给旧成绩换配置。

## 1. Public reproducibility / 公开复现

- [repository-inventory.tsv](repository-inventory.tsv) lists every tracked blob at the initial master (Git blob SHA-1, size, original path, proposed classification/path). It is a snapshot, not an instruction to delete or blindly move all entries.
- The public pinned commit already has an exact lock, source and v3 Black book. The public nextsp weight at both revisions has SHA-256 `9e519c21192d28a891fe364d0db5fe556e3143e291a066b7b9b31a5faac20c67`. The pinned cengine SHA-256 is `d2161d710361a8afefd9dfaab8f9d947fd1e6495c4c9f6a44484ef306e00b6af`. Preserve the entire frozen tree; don't merge bugfixes or alter evaluation definitions retroactively.
- Confirmed by local GCC + Python smoke tests on clean files: historical master Engine(join15) and public pinned Engine(nextsp-s7) both load and produce legal moves at depth 2, 1,000 nodes, books disabled. This is API/loader validation only; no benchmark rating is claimed.
- Master and pinned differ in cengine.py, csearch.c, nnue.c; the pinned tree also supplies v3 Black book. Use the exact public pinned blobs (not a privately supplied tarball). Preserve the old master core in an archive before promoting any files on a review branch. Keep legacy `cengine.Engine` parameter semantics and introduce a documented public entrypoint using the manifest's NEW arm; default user entrypoint selects nextsp-s7 with the exact public inputs, and offers an explicit fast-smoke override. No silent weight fallback. Whether to move root core or place a separate active directory depends on verified dependency/manifest checks.

## 2. Proposed layout / 目录方案

| Area | Intention |
|---|---|
| Root engine API, core, headers, selected public networks and books | Keep the active runtime flat initially, because the C loader and freeze manifest reference file names and hashes. Keep `engine_v516r.py`, `engine_v514.py`, `our_engine.py`, `match_runner.py`, `run_stage3_v514.py`, `adjudication.py` until dependency analysis proves otherwise. |
| `archive/legacy-root/` | Candidate historical root scripts, JSON/logs, older engine variants in the inventory. Preserve original bytes and path suffix and keep a migration table. Check dynamic imports, scripts, manifests, CI, CWD-relative paths and cross-directory data references before moving each bundle. Reproduce historical execution from its original commit; archive paths are not a new evaluation platform. If a file is still used, leave it at its original path and record why. |
| Existing experiment directories | Leave intact in stage A. Treat each complete bundle as a unit; don't detach manifests, raw data or summaries from the scripts that read them. |
| `docs/` | Build/usage, public evidence boundaries, inventory, historical/replay pointers, switch inventory. |
| `tests/` and `.github/workflows/` | Stage C only: deterministic low-cost compile and perft, adjudication and minimal inference smoke. |

Branch cleanup: classify refs by active/frozen, experimental, results, or unknown; do not infer liveness from name alone. No deletion, force push, rewrites, source/weight disclosure, or direct writes to master. A historical ref is not dead solely because its result is negative. A switch is not dead solely because its default is off; list its declaration, callers, manifest use, and test coverage before recommending removal.

## 3. Evidence limits / 数字与依赖对账

| Source | What is independently visible in this checkout |
|---|---|
| [Round-44 closeout](../round44-nextnet/closeout-report.md) | 1,244 holdout contrast pairs and 7,422 quiet rows yield exactly 9,910 rows. |
| [Round-44 training report](../round44-nextnet/train-report.md) | 1,234 pairs in the main scored contrast exam; 530.3 to 525.0. |
| [prep_selfplay.py](../round44-nextnet/prep_selfplay.py) | Writes all retained holdout rows to feature arrays and spho-meta.json, not evidence of a particular downstream ten-pair filter. |
| [train_nextnet.py](../round44-nextnet/train_nextnet.py) | Uses features and predicts spho; imports pool_spec; source alone does not establish the exam denominator. |

The reported difference of ten pairs is unresolved, not silently corrected to either count. To settle it, obtain the original audited holdout metadata with IDs/roles, scored pair input and analyzer code/output, join by pair ID, identify excluded/missing/duplicate pairs and reason, and reproduce the count plus 530.3/525.0. No training rerun or speculative data generation is needed to establish the denominator. Raw scoring data, audit logs and required feature modules/files are absent from this master checkout; see TRAINING.

2081.1 is the previous cnball-s7 384-game ladder rating, not the nextsp-s7 head-to-head rating. Do not infer a nextsp absolute ladder rating from +16.7 head-to-head. Record results only with publicly available evidence and its stated confidence interval/gate.

## 4. Stage gates / 分阶段验收

1. **A (this PR): documents and inventory only.** Correct actual tuple API, distinguish quick smoke and frozen competition, context of 2081.1, unresolved 1234/1244 discrepancy, and missing public dependencies. Check every inventory blob/size against initial master; no moves, engine changes, workflow triggers or private inputs.
2. **B: entrypoint and archive moves.** Review dependencies before each move; preserve all original source/data bytes (old revision and archived copy where replaced). Record the public source revision for imported pinned blobs. Verify archive paths map 1:1 to original Git blob hashes, every original file is accounted for, no unrelated modifications, and the pinned reference is unchanged. Test both frozen and public user entrypoints on a clean checkout. Avoid breaking active match runner imports or historical absolute/relative paths.
3. **C: small public CI and final validation.** Public standard GitHub-hosted Linux runner only, read-only token, no secrets or paid services, path-filtered/manual trigger, one short job with explicit timeout. Compile, known small perft cases and adjudication regression, then load selected public network with deterministic small-node smoke. Pin expected values to independently checked fixtures, not output guessed from the engine; do not run full ladder or training. Correctness candidates with new fingerprints must be tested separately from frozen baseline; unresolved historical known bugs are not falsely marked fixed.

After each stage, open a draft PR for review and wait for the maintainer's approval before progressing to the next stage. A merge or change in master is not performed by this cleanup. No publication of previously private source, weights or artifacts.

## Stage B implementation / 实际布局

This stage implements the default public nextsp-s7 entrypoint as `python changqing.py` (fast check `--smoke`) using isolated `engine/` and its SHA-256 checked public pinned files. The root historical C/Python implementation remains byte-identical and is not used by the default CLI. Isolation prevents a legacy Python/C module or .so from being accidentally loaded for the new entrypoint. The public reference manifest is copied verbatim; the reduced runtime is an inference entrypoint, not the complete formal competition runner. For full match reproduction, use the original public pinned commit and formal manifest.

[repository-moves.tsv](repository-moves.tsv) records 198 byte-identical relocations to archive/legacy-root and 36 candidates retained because they are directly or transitively referenced by retained code/data, based on exact filename/module references, generated-shard prefix checks and Python AST imports/string literals. This is a conservative static dependency check, not a proof that arbitrary external untracked scripts use no paths; historical reproductions should use their original commit. The original inventory remains unmodified as a review baseline.

[engine-switch-inventory.tsv](engine-switch-inventory.tsv) records the constructor defaults and NEW manifest settings. Explicit manifest options are active recorded configuration; implicit options are candidates for caller/coverage analysis, not proven dead. No switch is removed or redefined here.

## Stage C minimal CI / 极简CI

[CI and expectations](CI.md) documents the single PR-only public runner, independent perft reference, adjudication and inference smoke, and explicit frozen expected failures. No engine, network, or experiment source is rewritten in Stage C.
