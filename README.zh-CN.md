# 长青象棋引擎

[English](README.md) | **简体中文**

长青是一款开源中国象棋引擎，采用 C 语言搜索与评估核心、神经网络评估及 Python 接口。项目通过自对弈、与皮卡鱼的受控对局，以及有明确验收标准的训练实验，持续探索引擎的棋力提升。

## 引擎架构

- **搜索与棋盘表示：** `csearch.c`、`cboard.c`。
- **混合评估：** `eval_c.c`、`nnue.c`，结合人工设计的评估项与小型神经网络，网络输入包含子力位置和威胁关系（哪些棋子攻击哪些棋子）。
- **Python 接口与开局库：** `cengine.py` 加载 C 核心并管理开局库。

## 实测成绩

外部参照对手为皮卡鱼（2023-03-05 版），设置 `UCI_Elo=2000`，每步固定 120,000 搜索节点（`go nodes 120000`），不按时钟计时。裁判规则为长将、长捉判负，每局最多 240 半步。

### 上一版配置：对皮卡鱼 2,560 局

2026 年 12 月 21 日完成两批同口径测试，分别为 640 局和 1,920 局。采用 1,280 个配对开局局号，每个开局交换红黑各打一局。

| 执棋方 | 局数 | 胜 | 和 | 负 | 分数（95% 置信区间） |
|---|---:|---:|---:|---:|---:|
| 总体 | 2,560 | 1,058 | 580 | 922 | 2018.5 [2006.6, 2030.3] |
| 执红 | 1,280 | 583 | 277 | 420 | 2044.5 [2027.5, 2061.4] |
| 执黑 | 1,280 | 475 | 303 | 502 | 1992.7 [1976.0, 2009.3] |

### 第 44 轮：cnball-s7 天梯测评

在相同固定节点口径下与皮卡鱼进行 384 局对弈，`cnball-s7` 实测估计分数为 **2081.1（95% 置信区间 [2049.5, 2112.6]）**，其中执红 2110.3，执黑 2052.9。

### 第 44 轮：nextsp-s7 与 cnball-s7 头对头测评

入选网络 `nextsp-s7-net.bin` 与上一候选网络 `cnball-s7-net.bin` 进行 2,000 局对弈，双方每步均使用 6,049,792 搜索节点。

| 胜 | 和 | 负 | 相对 Elo（95% 置信区间） |
|---:|---:|---:|---:|
| 457 | 1,182 | 361 | **+16.7 [1.5, 31.9]** |

点估计超过了赛前预设的 +15 Elo 验收线，但置信区间并不能证明实际提升至少为 +15 Elo。

**成绩口径说明：** 2081.1 分属于 cnball-s7；不能把这一分数归给 nextsp-s7；上述头对头结果是本公开第 44 轮报告所保留的实测记录。nextsp 单独天梯的清单链接见下文，本快照尚无该场公开最终汇总。皮卡鱼 UCI_Elo 2000 是软件设置档位，不等同于真人棋力。本引擎尚未完成人类棋手棋力校准，不标注业余等级。

## 第 44 轮入选网络

`nextsp-s7-net.bin` 采用稀疏累加器、稠密分支及辅助输出头。

- 训练来源：8,800 局自对弈棋谱，由皮卡鱼以深度 16 标注。
- 数据规模：155,605 行，其中训练集 145,695 行、留出集 9,910 行，约四分之一为对比对子、四分之三为安静局面。
- 网络选拔：共训练 8 个随机种子，7 号种子通过预先设定的留出集评估，最终经上述头对头对局确认入选。
- 附加数据：随后生成 7,200 局自对弈（126,784 行），保留且未用于该轮训练。
- SHA-256：`9e519c21192d28a891fe364d0db5fe556e3143e291a066b7b9b31a5faac20c67`。

数据、审计流程、训练配方和验收门槛详见 [TRAINING.zh-CN.md](TRAINING.zh-CN.md)。第 44 轮原始记录见 [round44-nextnet/](round44-nextnet/)。

## 构建与运行

需要 Python 3 和 C 编译器。加载器首次使用时会自动编译共享库，也可以手动编译：

```bash
gcc -O3 -shared -fPIC -o _csearch.so csearch.c eval_c.c -I .
```

### 默认运行（nextsp-s7）

在仓库根目录运行：

```bash
python changqing.py --smoke
# 正常运行使用原公开参赛清单的 NEW 参数（包括 6,049,792 节点上限）：
python changqing.py
```

默认入口在独立的 `engine/` 目录启动原公开冻结版本，先核验源码和权重等文件 SHA-256，再运行。可用 `--fen`、`--nodes`、`--depth`、`--no-book` 做显式诊断覆盖；这些覆盖不是正式比赛成绩。`--smoke` 与 `--no-book` 同时关闭三种开局库（红方内置、红方深库、黑方深库）。CLI JSON 的 `opening_book` 表示开局库开关，`book_hit` 表示实际命中，`search_nodes` 为实搜节点。旧根目录 `cengine.py` 保留原历史API和源码，不与新入口混用。

### 先跑通当前 master 的历史 API
```python
import cengine
engine = cengine.Engine(depth=2, use_book=False, node_budget=1000)
board, turn = cengine.parse_fen(cengine.START_FEN)
move, score = engine.best_move(board, turn, max_nodes=1000)
assert move in cengine.legal_moves(board, turn)
print(cengine.move_to_uci(move), score)
```
该快速冒烟仅验证旧 API 和 join15 权重能运行，不代表比赛棋力。终局可能返回 `(None, score)`；正常返回值是 `(move, score)` 二元组。

### 运行已公开的 nextsp-s7 冻结参赛构建
根目录的历史 C 核心不能直接加载完整的参赛配置。使用隔离工作树检出已公开的 `79ac014af2820b21e74e7fabcd63abe7d990607b`，而不是从不同版本拼凑文件（以下命令在仓库根目录运行）：

```bash
git worktree add --detach ../changqing-pinned 79ac014af2820b21e74e7fabcd63abe7d990607b
cd ../changqing-pinned
python - <<'PYCODE'
import json
import cengine
from pathlib import Path
kwargs = json.loads(Path("match_manifest_h2h.json").read_text())["arms"]["NEW"]["kwargs"]
# 冒烟只用 1000 节点、深度 2、禁用查书，不是参赛计分。
kwargs.update(depth=2, node_budget=1000, use_book=False, red_book=False, black_book=False)
engine = cengine.Engine(**kwargs)
board, turn = cengine.parse_fen(cengine.START_FEN)
move, score = engine.best_move(board, turn, max_nodes=1000)
assert move in cengine.legal_moves(board, turn)
print(cengine.move_to_uci(move), score)
PYCODE
```

正式比赛使用冻结构建和清单原参数（含 6,049,792 节点、v3 黑方书、24+30 稠密特征、`see_mode=3`、`q_mode=5`），而非上面的快速冒烟。原参赛验身请见 [固定构建](https://github.com/18272100491bb-gif/changqing-xiangqi-engine/tree/79ac014af2820b21e74e7fabcd63abe7d990607b) 的 `pinned-lock.json` 与 `run_pinned.py`；1536 局 nextsp 天梯清单见 [对应分支](https://github.com/18272100491bb-gif/changqing-xiangqi-engine/tree/ladder/r45-nextsp-ladder1536)。本仓库的公开记录尚不等同于完整训练数据包、评估产物与外部调度环境。

本次仓库规整分阶段进行；[迁移清单与验收边界](docs/REPOSITORY_LAYOUT.md)、[实际移动逐文件映射](docs/repository-moves.tsv) 区分计划与已实施移动。

## 仓库导览

| 路径 | 内容 |
|---|---|
| `changqing.py`、`engine/` | 默认 nextsp-s7 入口及公开冻结运行时 |
| `csearch.c`、`cboard.c`、`eval_c.c`、`nnue.c` | 历史 C 搜索及评估核心 |
| `cengine.py` | Python 接口及开局库管理 |
| `nextsp-s7-net.bin` | 第 44 轮入选网络 |
| `combo-net.bin`、`join15-net.bin`、`small-net2.bin` | 历史网络 |
| `red-book-full.json`、`black-book-v2.json` | 红、黑方开局库 |
| [archive/legacy-root/](archive/legacy-root/) 及仍有引用的根目录文件 | 历史纯 Python 引擎版本、实验脚本与结果；原路径见迁移映射 |
| [TRAINING.md](TRAINING.md)、[TRAINING.zh-CN.md](TRAINING.zh-CN.md) | 训练与验收方法 |
| [round44-nextnet/](round44-nextnet/) | 第 44 轮对局记录、清单、总结 |
| `ablation-r28/`、`r40_variants/`、`s4-main/`、`s4-cal/`、`stage5-losses/`、`review-data/` | 历史实验记录 |

仓库保留成功与失败的实验记录，便于追溯引擎的开发过程与各轮评估依据。

## 极简回归测试

Linux 环境装 GCC 后运行 `python3 tests/ci_smoke.py`，检查公开冻结运行时编译、确定性 perft、终局和 TT 路径、裁定及 nextsp 冒烟。两处冻结版已知搜索缺口明确记为预期失败，不当作正确性通过；详见 [CI 验收口径](docs/CI.md)。

## 许可证

[MIT](LICENSE)。
