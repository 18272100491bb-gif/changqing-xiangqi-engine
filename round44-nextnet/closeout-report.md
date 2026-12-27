# CNB 自对弈收口（2026-12-22 03:00 CST）

- 最终包两片 cat 还原 `result-selfplay-w11.tar.gz`，33,934,968 字节，sha256 `3e2e1b20e895f154c1d537a32d00b9b8f92731a5c78458a3ee105fedf6ebecdd`，与主线给定值一致。
- 11 波 8,800 局（行内覆盖 8,744 局），155,605 行，核时花 363.5/384，summary 时间 2026-12-22 02:53:04。
- 审计全过：depth 全 16、杀棋 0、精确/镜像归一 FEN 全唯一、内部重复 0、跨 train/holdout 0、与真人对照 48,015 行及 blocklist 577,572 条外部撞车 0，删除 0 行。
- 训练边 145,695 行（对照对 18,300 对 + quiet 109,095），留出 9,910 行（对照对 1,244 对 + quiet 7,422）。|cp|>1200 的 245 行保留（脚本口径，只计数不删）。
- hum 500 行 sparse/dense54 逐位对拍 OK，`selfplay-features.npz` 已写（9,561,879 字节）。原始审计 JSON 在 prep-w11.log / selfplay-audit.json。
