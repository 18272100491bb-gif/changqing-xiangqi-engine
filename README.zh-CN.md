# 长青象棋引擎

[English](README.md) | **简体中文**

一个象棋引擎。搜索核心用 C 写（`csearch.c`、`cboard.c`、`eval_c.c`、`nnue.c`），由 `cengine.py` 从 Python 加载，开局库也由它管理。评估由手写项加一个小神经网络组成，网络的输入是子力位置和威胁关系（哪些子在攻击哪些子）。

开发已于 2026 年 12 月 25 日停止，项目就存档在这个状态。

## 实测成绩

以下所有测量的参照对手都是皮卡鱼（2023-03-05 版）。每场的对手都按节点数钉死（每步 `go nodes 120000`），不按时钟。裁判规则：长将、长捉判负，240 半步封顶。

**上一版配置——对皮卡鱼 UCI_Elo 2000，共 2560 局**（2026 年 12 月 21 日；同口径两批，640 局加 1920 局；1280 个配对开局局号，换色各打一局）：

| | 局数 | 胜 | 和 | 负 | 分数 [95%] |
|---|---|---|---|---|---|
| 总体 | 2560 | 1058 | 580 | 922 | 2018.5 [2006.6, 2030.3] |
| 执红 | 1280 | 583 | 277 | 420 | 2044.5 [2027.5, 2061.4] |
| 执黑 | 1280 | 475 | 303 | 502 | 1992.7 [1976.0, 2009.3] |

**最终网络选拔——头对头 2000 局：**最终网 `nextsp-s7-net.bin` 对上一代候选网 `cnball-s7-net.bin`，双方每步 6,049,792 节点：457 胜 1182 和 361 负，**+16.7 分，95% 区间 [1.5, 31.9]**。+15 的胜线在开打前已定死。

**cnball-s7 天梯核查——384 局：**同口径钉节点对皮卡鱼 UCI_Elo 2000，`cnball-s7` 得 **2081.1 分，95% 区间 [2049.5, 2112.6]**（执红 2110.3，执黑 2052.9）。这是 cnball-s7 的成绩。`nextsp-s7` 没有天梯测量，它唯一的实测成绩就是上面的头对头。

说明：皮卡鱼的 UCI_Elo 2000 是软件设置档位，不是真人分数。本引擎没有做过真人校准，没有标注任何业余等级。

## 最终网络

`nextsp-s7-net.bin`（SHA-256 `9e519c21192d28a891fe364d0db5fe556e3143e291a066b7b9b31a5faac20c67`）是一个稀疏累加器加稠密分支加辅助头的网络，训练数据是自对弈棋谱经皮卡鱼深 16 标注：8,800 局、155,605 行（训练 145,695 行 / 留出 9,910 行），约四分之一对比对子、四分之三安静局面。共训练 8 个种子，7 号种子先通过预先定死的留出集考试，再经上面的头对头确认入选。之后又生成了 7,200 局自对弈（126,784 行），归档未用。

数据、审计流程、训练配方和验收门槛写在 [TRAINING.zh-CN.md](TRAINING.zh-CN.md) 里。

## 仓库内容

- `csearch.c`、`cboard.c`、`eval_c.c`、`nnue.c`——C 搜索与评估核心
- `cengine.py`——C 核心的 Python 加载器，管理开局库
- `nextsp-s7-net.bin`——最终网络；`combo-net.bin`、`join15-net.bin`、`small-net2.bin` 是更早的网络
- `red-book-full.json`、`black-book-v2.json`——红方与黑方开局库
- `engine_v514.py` … `engine_v529.py`、`our_engine.py`——更早的纯 Python 引擎版本
- `TRAINING.md`、`TRAINING.zh-CN.md`——最终网络的训练与验收方法
- `round44-nextnet/`——最后一轮的原始记录（账本、清单、收官报告）
- `ablation-r28/`、`r40_variants/`、`s4-main/`、`s4-cal/`、`stage5-losses/`、`review-data/`——更早轮次与实验的记录
- `LICENSE`——MIT 许可证

仓库保留了全部轮次的记录，包括失败的实验，顶层文件较多。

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

上面的示例用的是仓库默认配置（join15 网络、v2 黑方书、至多 24 维特征、无 see_mode/q_mode），不是第 44 轮比赛用的配置，默认设置也加载不了 nextsp-s7 网络。第 44 轮比赛配置记录在 `round44-nextnet/manifest-h2h.json`（NEW 臂）：nextsp-s7 网络、v3 开局书、24 维威胁特征加 30 维进攻特征、see_mode=3、q_mode=5、每步 6,049,792 节点搜索预算。天梯比赛使用的确切参数记录在 `ladder/r44-search-ladder2000` 分支的比赛清单里。搜索开关在代码里默认关闭，以保证旧版本能逐位复现其记录行为；实测配置是显式打开的。

## 许可证

MIT。
