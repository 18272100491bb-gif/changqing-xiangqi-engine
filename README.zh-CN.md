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

**成绩口径说明：** 2081.1 分属于 cnball-s7；nextsp-s7 尚未进行单独天梯测试，其已测成绩仅为上述头对头对局。皮卡鱼 UCI_Elo 2000 是软件设置档位，不等同于真人棋力。本引擎尚未完成人类棋手棋力校准，不标注业余等级。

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

用法：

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

**快速运行与实测配置的区别：** 上面的示例用的是仓库默认配置（join15 网络、v2 黑方书、至多 24 维特征、无 see_mode/q_mode），不是第 44 轮比赛用的配置，默认设置也加载不了 nextsp-s7 网络。第 44 轮比赛配置记录在 `round44-nextnet/manifest-h2h.json`（NEW 实验组）：nextsp-s7 网络、v3 黑方开局库、24 维威胁特征加 30 维进攻特征、see_mode=3、q_mode=5、每步 6,049,792 节点搜索预算。天梯比赛使用的确切参数记录在 [ladder/r44-search-ladder2000](https://github.com/18272100491bb-gif/changqing-xiangqi-engine/tree/ladder/r44-search-ladder2000) 分支的比赛清单里。搜索开关在代码里默认关闭，以保证旧版本能逐位复现其记录行为；实测配置是显式打开的。

## 仓库导览

| 路径 | 内容 |
|---|---|
| `csearch.c`、`cboard.c`、`eval_c.c`、`nnue.c` | C 搜索及评估核心 |
| `cengine.py` | Python 接口及开局库管理 |
| `nextsp-s7-net.bin` | 第 44 轮入选网络 |
| `combo-net.bin`、`join15-net.bin`、`small-net2.bin` | 历史网络 |
| `red-book-full.json`、`black-book-v2.json` | 红、黑方开局库 |
| `engine_v514.py` … `engine_v529.py`、`our_engine.py` | 历史纯 Python 引擎版本 |
| [TRAINING.md](TRAINING.md)、[TRAINING.zh-CN.md](TRAINING.zh-CN.md) | 训练与验收方法 |
| [round44-nextnet/](round44-nextnet/) | 第 44 轮对局记录、清单、总结 |
| `ablation-r28/`、`r40_variants/`、`s4-main/`、`s4-cal/`、`stage5-losses/`、`review-data/` | 历史实验记录 |

仓库保留成功与失败的实验记录，便于追溯引擎的开发过程与各轮评估依据。

## 许可证

[MIT](LICENSE)。
