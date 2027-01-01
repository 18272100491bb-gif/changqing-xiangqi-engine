# Minimal public CI / 极简公开 CI

Run locally from a clean checkout on Linux with GCC and Python 3:

```bash
python3 tests/ci_smoke.py
```

The workflow runs only on relevant pull request paths, uses one standard GitHub-hosted public Ubuntu 24.04 x64 runner, read-only contents permission, no persisted checkout credentials, PR-number concurrency cancellation and a five-minute timeout. A guard skips execution if the repository becomes private. No upload/cache, paid service, external compute, full ladder or training. See [GitHub Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions) and [runner reference](https://docs.github.com/en/actions/reference/runners/github-hosted-runners). The checkout action is pinned to v4.2.2's commit. The test command requires no package downloads.

## Reference / 测试依据

- Initial-position C move-generation perft depths 0–2: 1, 44, 1,920. The first is the definition; 44 is independently enumerable (rook 4, knight 4, elephant 4, advisor 2, king 1, cannon 24, pawn 5). Depths 1 and 2 were cross-checked via a separate Pikafish dev 2023-03-05 UCI `position startpos` and `go perft 1` / `go perft 2` run; the output was 44 / 1,920. [Official Pikafish repository](https://github.com/official-pikafish/Pikafish). The CI itself only needs the small numerical fixtures, not an external executable or network.
- Terminal checkmate and stalemate fixtures are synthetic, with no legal moves; both are losses under Xiangqi rules. Root API must return no move, score -100000. The checked recursive qsearch must return -99997 at ply 3. Cold mate scores at differing ply must reflect the true distance.
- Adjudication uses the existing `test_adjudication.py` script; it is a script with assertions, not a unittest discovery suite.
- A 1,000-node depth-2 book-disabled nextsp inference checks the default launcher and the exact pinned public runtime SHA-256; the independent public-pinned reference move/score was c0e2/120. Separate legal red and black book positions require a real hit with books enabled (zero search nodes), and real search with both `--smoke` and `--no-book` (no book hit, positive search nodes). Neither check alters the pinned engine or manifest.

## Frozen expected failures / 冻结版已知缺口

The workflow asserts a specific public frozen baseline signature. Both known defects are printed as **XFAIL**, not counted as correctness passes. It fails on unexpected differences (including an unexpectedly fixed signature), so future fixes require intentional version-specific expectations, not silent acceptance. Only the public frozen runtime is checked here; the isolated fix candidates have not been tested by this workflow.

| Case | Frozen observed value | Corrected-candidate target | Status |
|---|---:|---:|---|
| bug03: non-check, no legal move, recursive qsearch at ply 3 | -3055 | -99997 | Known failure; do not claim fixed |
| bug02: same board TT mate score at ply 3 after ply 1 cached result | 99998 | 99996 (same as independent cold ply 3) | Known failure; do not claim fixed |

The tests build the public search source in a temporary translation unit, not change its bytes. A normal CI success means all ordinary assertions and the explicit frozen expected-failure characterization matched. It does not establish chess strength, correct all search paths, or test/merge the repair or wider-network candidates. The root threat-detection gap is separate and not covered by these two fixtures.

Local rehearsal from clean files: approximately 17 seconds on one cloud computer, with no paid remote job. Timing on the hosted runner is not claimed until it runs.
