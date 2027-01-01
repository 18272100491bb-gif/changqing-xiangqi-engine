# Historical root archive / 历史根目录归档

The files moved here are byte-identical historical artifacts. See [the migration map](../../docs/repository-moves.tsv) for the original path and Git blob SHA for each. Existing experiment bundles remain in their original directories. Files still referenced by retained source/scripts are left in place.

To reproduce an older experiment with its original imports, paths, weights and working directory, check out the original public revision (initial master `fa588f2405e310d6cc4e5a5143ff10b59abc5727`, or the exact experiment's own manifest commit) in a separate worktree. Do not treat archive scripts as new active entrypoints. Historical logs, reports and source are retained rather than erased. No historical benchmark is recomputed by this move.
