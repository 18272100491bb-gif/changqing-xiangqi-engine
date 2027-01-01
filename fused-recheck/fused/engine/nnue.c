/* 第四十一轮「第一个小网络」C 侧网络评估（开关项，默认关）。
 *
 * 规格以训练线 small-net1/NET_SPEC.md 为准，逐项对齐（对齐记录在
 * small-net1-c/harness-report.md §2）。骨架先行版自创的权重格式
 * 和语义开关已删——C 直接读训练线导出的 small-net1.bin
 * （CQNN1），中间不加转换层，少一层就少一处对不上的地方。
 *
 * 语义（NET_SPEC §1-3，写死，不做成开关）：
 * - 双视角子力-位置特征，每视角 1260 = 2（己方/对方）* 7（子种）
 *   * 90（格），idx = ((rel*7)+type)*90 + sq_persp。黑视角只翻 y
 *   （y->9-y，x 不变），不是转 180 度。
 * - 两视角共用特征表；累加器 128/视角，行棋方在前拼 256 ->
 *   32 -> 32 -> 1，各隐藏层 ClippedReLU 截 [0,1]。
 * - 网络原始输出是行棋方视角，乘文件头 out_scale（1120）得咱分，
 *   本文件对外一律翻成红方视角。出口钳 ±20000（NET_SPEC §3 建议）。
 * - r42 网络 v2（CQNN2，开关 nnue_v2 默认关）：只换特征下标，
 *   idx = ((rel*7)+type)*50 + y_c*5 + min(x,8-x)，700 特征，黑视角
 *   仍只翻 y（y_c=9-y，x 原样再折）。逐子折叠所以镜像分差构造性恒 0，
 *   累加器/稠密层/增量栈跟 v1 一字不差——增量仍是至多两子加减，
 *   不存在朝向翻转要整层重算这回事。版本由文件头 magic+version 定，
 *   维度必须跟该版本逐项对上，cengine 再拿开关跟文件头对一次账，
 *   不许「开关说 v2、文件是 v1」这种错配静默跑。两版特征表都常驻，
 *   按当前加载的版本选表，同进程两臂交替换权重不会串表；换权重
 *   一律作废增量栈，旧权重算的累加器没有被读到的机会。
 * - float 不量化。全量重算是第一版路径，保留作对照；本文件后半
 *   是增量累加器（NET_SPEC §4，懒惰栈，开关默认关），设计与安全
 *   论证写在那一节开头，对拍/速度账在 round41/net-incremental-r41.md。
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>

#define NN_FEAT_V1 1260
#define NN_FEAT_V2 700
#define NN_ACC 128
#define NN_L1 32
#define NN_L2 32

/* CQNN1 头：8 字节 magic + int32x5 + float32，共 32 字节无填充。
 * 逐字段读，不靠 struct 对齐。 */
static float g_nn_scale = 0.0f;

static float *g_ft_w = NULL;   /* [g_nn_feat][NN_ACC]，特征主序（稀疏累加） */
static int g_nn_version = 0;   /* 1=CQNN1 全展开，2=CQNN2 折叠 */
static int g_nn_feat = 0;
static float *g_ft_b = NULL;   /* [NN_ACC] */
static float *g_l1_w = NULL;   /* [NN_L1][2*NN_ACC]，输出主序 */
static float *g_l1_b = NULL;
static float *g_l2_w = NULL;   /* [NN_L2][NN_L1] */
static float *g_l2_b = NULL;
static float *g_out_w = NULL;  /* [NN_L2] */
static float g_out_b = 0.0f;
static int g_nn_loaded = 0;
static char g_nn_path[512] = "";

/* r44 手工威胁旁路（CQNN3 = CQNN2 折叠主干 + 威胁块，开关默认关）。
 * 特征语义以训练侧 round44/collision-census/threats.py + eyes/prep.py
 * 为真相（本文件威胁节逐条对），眼睛干净重测 +41/+61 就是这套：
 * T1 打敌子对（攻方相对行棋方/攻子种/目标种/目标有没有根，打将帅的
 * 砍掉）、D1 守己子对、24 稠密计数（炮架/马腿/象眼/将帅隔子），
 * 占用率砍完重编号。砍法不写死在 C 里——t1_map/d1_map/dense_idx
 * 随权重文件走，训练线换教材换砍法都不用改引擎、更没机会两边
 * 各抄一份抄岔。重复 id 保留重复（训练 EmbeddingBag sum 就是这么
 * 吃的，两个车打同一个无根炮是两份权重，不是笔误）。稠密项按
 * 文件里的 mu/sd 标准化（训练教材上算的），旁路和主干在取整前
 * 相加。开关关着时威胁代码一步不走，分数跟 r44 逐位一致；
 * 开着却没加载 CQNN3 直接 abort，不静默少算旁路。 */
#define NN_T1_RAW 196
#define NN_D1_RAW 98
#define NN_DENSE_RAW 54  /* 24 威胁 + 30 攻势(见 nn_initiative_feats) */
static int g_threat_on = 0;
static int g_threat_loaded = 0;
static int g_th_nsparse = 0, g_th_ndense = 0;
static short g_th_t1_map[NN_T1_RAW];   /* -1=砍了（含打将帅） */
static short g_th_d1_map[NN_D1_RAW];   /* 值已含稀疏偏移 */
static short g_th_dense_idx[NN_DENSE_RAW];
static float *g_th_tsp = NULL, *g_th_tdn = NULL;
static float *g_th_mu = NULL, *g_th_sd = NULL;
static float g_th_bias = 0.0f;
static long long g_th_evals = 0;
void nnue_set_threat(int on) { g_threat_on = on; }
int nnue_get_threat(void) { return g_threat_on; }
long long nnue_threat_evals(void) { return g_th_evals; }
void nnue_threat_reset_counters(void) { g_th_evals = 0; }

/* 返回 0 成功；负数 = 拒绝加载（原因打 stderr），调用方必须当硬错误。
 * 同路径重复加载直接返回 0：比赛进程里红黑两臂交替走，每步调
 * best_move 都会声明自己要的权重路径，不能每步真读一遍盘。 */
void nn_inc_invalidate(void);  /* 增量节在文件后半 */
int nnue_load(const char *path) {
    if (g_nn_loaded && strcmp(g_nn_path, path) == 0) return 0;
    FILE *f = fopen(path, "rb");
    if (!f) {
        fprintf(stderr, "NNUE: cannot open weights %s\n", path);
        return -1;
    }
    char magic[8]; int32_t iv[5]; float scale;
    if (fread(magic, 1, 8, f) != 8 || fread(iv, 4, 5, f) != 5 ||
        fread(&scale, 4, 1, f) != 1) {
        fprintf(stderr, "NNUE: short header in %s\n", path);
        fclose(f); return -2;
    }
    int ver, feat;
    if (memcmp(magic, "CQNN1\0\0\0", 8) == 0 && iv[0] == 1) {
        ver = 1; feat = NN_FEAT_V1;
    } else if (memcmp(magic, "CQNN2\0\0\0", 8) == 0 && iv[0] == 2) {
        ver = 2; feat = NN_FEAT_V2;
    } else if (memcmp(magic, "CQNN3\0\0\0", 8) == 0 && iv[0] == 3) {
        ver = 3; feat = NN_FEAT_V2;  /* 主干就是 CQNN2，后面跟威胁块 */
    } else {
        fprintf(stderr, "NNUE: bad magic/version in %s "
                        "(want CQNN1 v1, CQNN2 v2 or CQNN3 v3)\n", path);
        fclose(f); return -3;
    }
    if (iv[1] != feat || iv[2] != NN_ACC || iv[3] != NN_L1 ||
        iv[4] != NN_L2) {
        fprintf(stderr,
                "NNUE: dims %d/%d/%d/%d != v%d compiled %d/%d/%d/%d in %s. "
                "Refusing (recompile with new dims, do not guess).\n",
                iv[1], iv[2], iv[3], iv[4], ver,
                feat, NN_ACC, NN_L1, NN_L2, path);
        fclose(f); return -4;
    }
    if (!(scale > 0.0f) || !isfinite(scale)) {
        fprintf(stderr, "NNUE: bad out_scale in %s\n", path);
        fclose(f); return -5;
    }
    size_t counts[7] = {
        (size_t)feat * NN_ACC, NN_ACC,
        (size_t)NN_L1 * 2 * NN_ACC, NN_L1,
        (size_t)NN_L2 * NN_L1, NN_L2, NN_L2};
    float **dst[7] = {&g_ft_w, &g_ft_b, &g_l1_w, &g_l1_b,
                      &g_l2_w, &g_l2_b, &g_out_w};
    for (int k = 0; k < 7; k++) {
        free(*dst[k]);
        *dst[k] = (float *)malloc(counts[k] * sizeof(float));
        if (!*dst[k] ||
            fread(*dst[k], sizeof(float), counts[k], f) != counts[k]) {
            fprintf(stderr, "NNUE: truncated weights (block %d) in %s\n",
                    k, path);
            fclose(f); g_nn_loaded = 0; return -6;
        }
    }
    if (fread(&g_out_b, sizeof(float), 1, f) != 1) {
        fprintf(stderr, "NNUE: missing output bias in %s\n", path);
        fclose(f); g_nn_loaded = 0; return -6;
    }
    g_threat_loaded = 0;
    if (ver == 3) {
        /* 威胁块：int32 nsparse,ndense；int16 t1_map[196],d1_map[98],
         * dense_idx[ndense]；float32 tsp[nsparse],tdn[ndense],bias,
         * mu[ndense],sd[ndense]。导出侧是 combo/export_cqnn3.py，
         * 两边对不上就在这里拒绝，不带病跑。 */
        int32_t tv[2];
        if (fread(tv, 4, 2, f) != 2 || tv[0] <= 0 ||
            tv[0] > NN_T1_RAW + NN_D1_RAW || tv[1] <= 0 ||
            tv[1] > NN_DENSE_RAW) {
            fprintf(stderr, "NNUE: bad threat dims in %s\n", path);
            fclose(f); g_nn_loaded = 0; return -9;
        }
        g_th_nsparse = tv[0]; g_th_ndense = tv[1];
        if (fread(g_th_t1_map, 2, NN_T1_RAW, f) != NN_T1_RAW ||
            fread(g_th_d1_map, 2, NN_D1_RAW, f) != NN_D1_RAW ||
            fread(g_th_dense_idx, 2, g_th_ndense, f) != (size_t)g_th_ndense) {
            fprintf(stderr, "NNUE: truncated threat maps in %s\n", path);
            fclose(f); g_nn_loaded = 0; return -9;
        }
        for (int i = 0; i < NN_T1_RAW; i++)
            if (g_th_t1_map[i] < -1 || g_th_t1_map[i] >= g_th_nsparse) goto th_bad;
        for (int i = 0; i < NN_D1_RAW; i++)
            if (g_th_d1_map[i] < -1 || g_th_d1_map[i] >= g_th_nsparse) goto th_bad;
        for (int i = 0; i < g_th_ndense; i++)
            if (g_th_dense_idx[i] < 0 || g_th_dense_idx[i] >= NN_DENSE_RAW) goto th_bad;
        {
            float **td[4] = {&g_th_tsp, &g_th_tdn, &g_th_mu, &g_th_sd};
            size_t tc[4] = {(size_t)g_th_nsparse, (size_t)g_th_ndense,
                            (size_t)g_th_ndense, (size_t)g_th_ndense};
            /* 盘上顺序 tsp,tdn,bias,mu,sd：bias 夹在 tdn 和 mu 中间 */
            for (int k = 0; k < 4; k++) {
                free(*td[k]);
                *td[k] = (float *)malloc(tc[k] * sizeof(float));
                if (!*td[k] || fread(*td[k], sizeof(float), tc[k], f) != tc[k]) {
                    fprintf(stderr, "NNUE: truncated threat weights in %s\n", path);
                    fclose(f); g_nn_loaded = 0; return -9;
                }
                if (k == 1 && fread(&g_th_bias, sizeof(float), 1, f) != 1) {
                    fprintf(stderr, "NNUE: missing threat bias in %s\n", path);
                    fclose(f); g_nn_loaded = 0; return -9;
                }
            }
            for (int k = 0; k < 4; k++)
                for (size_t i = 0; i < tc[k]; i++)
                    if (!isfinite((*td[k])[i])) goto th_bad;
            if (!isfinite(g_th_bias)) goto th_bad;
            for (int i = 0; i < g_th_ndense; i++)
                if (!(g_th_sd[i] > 0.0f)) goto th_bad;
        }
        g_threat_loaded = 1;
        if (0) {
        th_bad:
            fprintf(stderr, "NNUE: bad threat block in %s\n", path);
            fclose(f); g_nn_loaded = 0; return -9;
        }
    }
    /* 尾巴必须干净：多出来的字节说明布局理解错了，不许装没看见。 */
    if (fgetc(f) != EOF) {
        fprintf(stderr, "NNUE: trailing bytes in %s (layout mismatch)\n",
                path);
        fclose(f); g_nn_loaded = 0; return -7;
    }
    fclose(f);
    for (int k = 0; k < 7; k++)
        for (size_t i = 0; i < counts[k]; i++)
            if (!isfinite((*dst[k])[i])) {
                fprintf(stderr, "NNUE: non-finite weight block %d in %s\n",
                        k, path);
                g_nn_loaded = 0; return -8;
            }
    if (!isfinite(g_out_b)) { g_nn_loaded = 0; return -8; }
    g_nn_scale = scale;
    g_nn_version = ver;
    g_nn_feat = feat;
    nn_inc_invalidate();  /* 换了权重，旧累加器栈整栈作废 */
    strncpy(g_nn_path, path, sizeof(g_nn_path) - 1);
    g_nn_path[sizeof(g_nn_path) - 1] = 0;
    g_nn_loaded = 1;
    return 0;
}

int nnue_is_loaded(void) { return g_nn_loaded; }
int nnue_version(void) { return g_nn_loaded ? g_nn_version : 0; }

/* 黑视角格号：只翻 y（NET_SPEC §2）。
 * nn_feat[视角][子码 0..13][格] = 特征号，增量更新查表用；公式与
 * 全量路径逐字同一套（rel 对调 + 黑视角翻 y），对拍时两条路互为
 * 见证，查表抄错一位对拍立刻红。 */
static int nn_sq_black[90];
/* nn_feat[版本-1][视角][子码][格]：v1 全展开 90 格/子种，v2 折叠
 * 50 格/子种（y_c*5+min(x,8-x)）。全量和增量都只查这张表，
 * 公式只有这一份，两条路没机会各抄一份抄岔。 */
static short nn_feat[2][2][14][90];
static int nn_sq_ready = 0;
static void nn_sq_init(void) {
    for (int i = 0; i < 90; i++) nn_sq_black[i] = (9 - i / 9) * 9 + i % 9;
    for (int p = 0; p < 14; p++) {
        int type = p % 7, red_piece = p < 7;
        for (int i = 0; i < 90; i++) {
            int y = i / 9, x = i % 9;
            int fx = x < 8 - x ? x : 8 - x;
            nn_feat[0][0][p][i] =
                (short)((((red_piece ? 0 : 1) * 7) + type) * 90 + i);
            nn_feat[0][1][p][i] =
                (short)((((red_piece ? 1 : 0) * 7) + type) * 90 +
                        nn_sq_black[i]);
            nn_feat[1][0][p][i] =
                (short)((((red_piece ? 0 : 1) * 7) + type) * 50 +
                        y * 5 + fx);
            nn_feat[1][1][p][i] =
                (short)((((red_piece ? 1 : 0) * 7) + type) * 50 +
                        (9 - y) * 5 + fx);
        }
    }
    nn_sq_ready = 1;
}

/* 点积用四个部分和：现有构建命令是 gcc -O3 没开 -ffast-math，
 * 单累加器的浮点归约编译器不许重排，会串成一条依赖链。四路部分和
 * 是确定性的（同输入永远同输出），与 Python 参考实现的差在对拍
 * 容差的量级内，容差写在 parity 脚本里。 */
static float nn_dot(const float *w, const float *x, int n) {
    float s0 = 0.0f, s1 = 0.0f, s2 = 0.0f, s3 = 0.0f;
    int i = 0;
    for (; i + 4 <= n; i += 4) {
        s0 += w[i] * x[i];
        s1 += w[i + 1] * x[i + 1];
        s2 += w[i + 2] * x[i + 2];
        s3 += w[i + 3] * x[i + 3];
    }
    for (; i < n; i++) s0 += w[i] * x[i];
    return (s0 + s1) + (s2 + s3);
}

static float nn_crelu(float v) {
    return v < 0.0f ? 0.0f : (v > 1.0f ? 1.0f : v);
}

/* 没加载权重时调用是程序错误：直接 abort，不许静默回退旧评估——
 * 开关开着却在用旧评估打比赛，正是验明正身那套要治的病。 */
static void nn_require_weights(const char *what) {
    if (!g_nn_loaded) {
        fprintf(stderr, "NNUE: %s called with no weights loaded\n", what);
        abort();
    }
    if (!nn_sq_ready) nn_sq_init();
}

/* 全量重算双视角累加器（第一版路径逐字保留：偏置起步、按格号
 * 升序加子。增量版跟它的唯一差别只许是 float 加减顺序）。 */
static void nn_acc_full(const signed char *b, float acc[2][NN_ACC]) {
    memcpy(acc[0], g_ft_b, sizeof(acc[0]));
    memcpy(acc[1], g_ft_b, sizeof(acc[1]));
    for (int i = 0; i < 90; i++) {
        int p = b[i];
        if (p < 0) continue;
        /* 红视角：红子 rel=0，黑子 rel=1；黑视角 rel 对调、只翻 y。
         * 下标全走 nn_feat（v1/v2 按加载版本选），跟增量版同一张表。 */
        int fr = nn_feat[g_nn_version >= 2 ? 1 : 0][0][p][i];
        int fb = nn_feat[g_nn_version >= 2 ? 1 : 0][1][p][i];
        const float *wr = g_ft_w + (size_t)fr * NN_ACC;
        const float *wb = g_ft_w + (size_t)fb * NN_ACC;
        for (int j = 0; j < NN_ACC; j++) acc[0][j] += wr[j];
        for (int j = 0; j < NN_ACC; j++) acc[1][j] += wb[j];
    }
}

/* 累加器 -> 网络分（红方视角咱分，未取整）。全量和增量共用这一
 * 份前向，所以两条路对拍出来的差只可能来自累加器本身，不会被
 * 前向里抄错一处搅浑。stm 只影响拼接顺序和出口符号，特征里没有
 * 行棋方——空着（棋盘不动、只换行棋方）因此天然正确，不用特判。 */
static double nn_forward(const float acc[2][NN_ACC], int stm) {
    int first = stm;  /* 行棋方在前 */
    float x[2 * NN_ACC];
    for (int j = 0; j < NN_ACC; j++)
        x[j] = nn_crelu(acc[first][j]);
    for (int j = 0; j < NN_ACC; j++)
        x[NN_ACC + j] = nn_crelu(acc[first ^ 1][j]);
    float h1[NN_L1], h2[NN_L2];
    for (int o = 0; o < NN_L1; o++)
        h1[o] = nn_crelu(g_l1_b[o] +
                         nn_dot(g_l1_w + (size_t)o * 2 * NN_ACC, x,
                                2 * NN_ACC));
    for (int o = 0; o < NN_L2; o++)
        h2[o] = nn_crelu(g_l2_b[o] +
                         nn_dot(g_l2_w + (size_t)o * NN_L1, h1, NN_L1));
    float raw = g_out_b + nn_dot(g_out_w, h2, NN_L2);
    double score = (double)raw * (double)g_nn_scale;  /* 行棋方咱分 */
    if (stm == 1) score = -score;
    return score;
}

static int nn_round(double s) {
    /* 夹住别撞上搜索的绝杀分（-100000+ply）和 INF：训练再离谱
     * 也不能让静态分冒充绝杀。±20000 咱分远超正常局面（车=900）。 */
    if (s > 20000.0) s = 20000.0;
    if (s < -20000.0) s = -20000.0;
    /* 手写四舍五入（.5 远离零）：构建命令没带 -lm，别给链接添依赖 */
    return (int)(s >= 0.0 ? s + 0.5 : s - 0.5);
}


/* ===================================================================
 * r44 手工威胁特征（按子枚举攻守对，不逐格问 attacked——aux 线
 * 实测笨办法贵十倍）。语义逐条照训练侧 threats.py extract()，
 * 两处跟 aux 的 bench_threat.c 不一样、别照 bench 改回来：
 * 1) cannon_atk 只数炮打着的敌子，bench 把架后有子（含己子）全数了；
 * 2) 马腿被塞数的是四个正交邻格里在盘上且有子的，不管那条腿的
 *    两个落点在不在盘上（马贴边、腿在盘上落点全出界也算塞），
 *    bench 先过滤落点才数腿，贴边的马会少数。
 * 其余口径：伪合法攻击（车停第一子、炮隔恰一架、马看腿、象看眼
 * 不过河、仕将限九宫、兵过河才横），有根=目标格被己方任一子
 * 伪合法守着（虚守/回吃合法性不算，训练就是这个口径，C 不许
 * 自作主张变聪明）。行棋方相对：rel 0=行棋方 1=对方，坐标用
 * 绝对盘面算攻击、rel 只进编号，跟训练侧先翻到行棋方视角等价
 * （对拍在 combo/parity_threat.py，全集逐局面比对）。
 * =================================================================== */


/* ===================================================================
 * r44 攻势特征（dense[24..53]，30 个稠密标量，训练侧直接调本函数
 * 提取，所以训练和引擎只有这一份口径，没有 Python 副本可漂移）
 *
 * 为什么加：700 折叠落子特征看不见子与子的关系，威胁旁路补了
 * 谁打谁/谁守谁，但先手这块还是空的——活动量、开放线、装弹炮、
 * 九宫压力都不在输入里。败局分类（exchange-losses，325 手小交换
 * 坏手）显示病灶正在这儿：兵的价格标对了，吃兵卖掉的先手没标价。
 * 悬子和原始攻击计数故意不加：静态搜索在叶面先兑现一轮吃子，
 * 再标一遍是重复记账，威胁稀疏项也已经盖住了打子对。
 *
 * 口径（伪合法，不看牵制/将军，跟威胁旁路同一档近似）：
 * rel 0=行棋方 1=对方，每边 14 项（dense[24+rel*14+k]）：
 *   0/1/2 车/炮/马活动量 = 伪合法落点数之和（空格+敌子；
 *         炮的落点含隔恰一架打到的敌子，不含架后空格）
 *   3     困子数：车/炮落点<=2 或马落点<=1 的大子个数
 *   4/5   车占开放线（该路无任何兵）/半开放线（无己兵、有敌兵）
 *   6/7   装弹炮射线数：恰一架、架后第一子是敌子，且它在敌九宫
 *         内（6）或本身是车马炮（7）。两项可重叠，线性旁路不怕
 *   8     中炮装弹：中路炮朝敌方恰一架打到敌子
 *   9     九宫压力：车炮马兵打到敌九宫九格的次数（炮按攻击图算，
 *         即架后空格也算被打、到第一个子为止；其余按落点/射线）
 *   10    敌九宫被打到的格子数（去重，封顶 9）
 *   11    攻九宫的子数减一（下限 0）：第二、第三个攻子才算协同
 *   12/13 过河大子数 / 深入敌方底三行的大子数
 * dense[52]=1 恒定项（行棋方相对编码里它就是先手/轮到谁走的价格），
 * dense[53]=双方大子总数（跟恒定项配对读：先手价随子力多少变）。
 * 镜像和换色都构造性不变：全部计数不分左右，rel 只认行棋方。
 * =================================================================== */
static void nn_initiative_feats(const signed char *b, int stm, int *dense) {
    static const int DIRS[4][2] = {{1,0},{-1,0},{0,1},{0,-1}};
    int pawn_file[2][9] = {{0}};
    int palace_hit[2][90] = {{0}};   /* [rel] 敌九宫格被打标记 */
    int attackers[2] = {0, 0};
    int majors = 0;
    for (int i = 0; i < 90; i++)
        if (b[i] >= 0 && b[i] % 7 == 6) pawn_file[b[i] < 7 ? 0 : 1][i % 9]++;
    for (int i = 0; i < 90; i++) {
        int p = b[i];
        if (p < 0) continue;
        int color = p < 7 ? 0 : 1, t = p % 7;
        int rel = color == stm ? 0 : 1;
        int *d = dense + 24 + rel * 14;
        int x = i % 9, y = i / 9;
        /* 敌九宫：红攻 y 0..2，黑攻 y 7..9，x 3..5 */
        int py0 = color == 0 ? 0 : 7;
#define IN_PALACE(nx, ny) ((nx) >= 3 && (nx) <= 5 && (ny) >= py0 && (ny) <= py0 + 2)
        int hit_palace = 0;
#define PRESS(nx, ny) do { if (IN_PALACE(nx, ny)) { d[9]++; \
        palace_hit[rel][(ny)*9+(nx)] = 1; hit_palace = 1; } } while (0)
        if (t == 0 || t == 5 || t == 1) {
            majors++;
            if (color == 0 ? y <= 4 : y >= 5) d[12]++;
            if (color == 0 ? y <= 2 : y >= 7) d[13]++;
        }
        if (t == 0) {                    /* 车 */
            int mob = 0;
            for (int k = 0; k < 4; k++) {
                int nx = x, ny = y;
                for (;;) {
                    nx += DIRS[k][0]; ny += DIRS[k][1];
                    if (nx < 0 || nx > 8 || ny < 0 || ny > 9) break;
                    PRESS(nx, ny);
                    if (b[ny*9+nx] >= 0) {
                        if ((b[ny*9+nx] < 7 ? 0 : 1) != color) mob++;
                        break;
                    }
                    mob++;
                }
            }
            d[0] += mob;
            if (mob <= 2) d[3]++;
            if (!pawn_file[color][x])
                d[pawn_file[color ^ 1][x] ? 5 : 4]++;
        } else if (t == 5) {             /* 炮 */
            int mob = 0;
            for (int k = 0; k < 4; k++) {
                int nx = x, ny = y, screens = 0;
                for (;;) {
                    nx += DIRS[k][0]; ny += DIRS[k][1];
                    if (nx < 0 || nx > 8 || ny < 0 || ny > 9) break;
                    int q = b[ny*9+nx];
                    if (screens == 0) {
                        if (q < 0) { mob++; continue; }
                        screens = 1; continue;
                    }
                    /* 架后：攻击图到第一个子为止，落点只认敌子 */
                    PRESS(nx, ny);
                    if (q >= 0) {
                        if ((q < 7 ? 0 : 1) != color) {
                            mob++;
                            if (IN_PALACE(nx, ny)) d[6]++;
                            if (q % 7 == 0 || q % 7 == 1 || q % 7 == 5) d[7]++;
                            if (x == 4 && DIRS[k][0] == 0 &&
                                DIRS[k][1] == (color == 0 ? -1 : 1)) d[8]++;
                        }
                        break;
                    }
                }
            }
            d[1] += mob;
            if (mob <= 2) d[3]++;
        } else if (t == 1) {             /* 马 */
            static const int KD[8][4] = {{1,-2,0,-1},{-1,-2,0,-1},
                {1,2,0,1},{-1,2,0,1},{2,-1,1,0},{2,1,1,0},
                {-2,1,-1,0},{-2,-1,-1,0}};
            int mob = 0;
            for (int k = 0; k < 8; k++) {
                int nx = x + KD[k][0], ny = y + KD[k][1];
                if (nx < 0 || nx > 8 || ny < 0 || ny > 9) continue;
                if (b[(y+KD[k][3])*9 + (x+KD[k][2])] >= 0) continue;
                PRESS(nx, ny);
                if (b[ny*9+nx] < 0 || (b[ny*9+nx] < 7 ? 0 : 1) != color) mob++;
            }
            d[2] += mob;
            if (mob <= 1) d[3]++;
        } else if (t == 6) {             /* 兵只进九宫压力 */
            int ny = y + (color == 0 ? -1 : 1);
            if (ny >= 0 && ny < 10) PRESS(x, ny);
            if (color == 0 ? y <= 4 : y >= 5) {
                if (x > 0) PRESS(x - 1, y);
                if (x < 8) PRESS(x + 1, y);
            }
        }
        if (hit_palace) attackers[rel]++;
#undef PRESS
#undef IN_PALACE
    }
    for (int rel = 0; rel < 2; rel++) {
        int *d = dense + 24 + rel * 14, sq = 0;
        for (int i = 0; i < 90; i++) sq += palace_hit[rel][i];
        d[10] = sq;
        d[11] = attackers[rel] > 0 ? attackers[rel] - 1 : 0;
    }
    dense[52] = 1;
    dense[53] = majors;
}

/* ids 至少 720 格，dense 54 格。raw_mode=0 给训练 sp 口径（砍打
 * 将帅 T1、过映射表、重复保留），=1 给原始口径（T1 0..195 含打
 * 将帅、D1 196+0..97），对拍两层都验。返回 id 数。 */
int nn_threat_feats(const signed char *b, int stm, int *ids, int *dense,
                    int raw_mode) {
    static const int DIRS[4][2] = {{1,0},{-1,0},{0,1},{0,-1}};
    /* 攻守对：攻方颜色/子种、目标格/颜色/子种 */
    int pc[720], pt[720], ps[720], qc[720], qt[720], np = 0;
    int king[2] = {-1, -1};
    const int init = raw_mode || g_th_ndense > 24;
    int pawn_file[2][9] = {{0}}, attackers[2] = {0,0}, majors=0;
    unsigned palace_hit[2]={0,0};
    if(init) for(int i=0;i<90;i++) if(b[i]>=0 && b[i]%7==6) pawn_file[b[i]<7?0:1][i%9]++;
    for (int i = 0; i < NN_DENSE_RAW; i++) dense[i] = 0;
    for (int i = 0; i < 90; i++) {
        int p = b[i];
        if (p < 0) continue;
        int color = p < 7 ? 0 : 1, t = p % 7;
        int rel = color == stm ? 0 : 1;
        int x = i % 9, y = i / 9;
        if (t == 4) king[color] = i;
        int *di = dense+24+rel*14, py0=color==0?0:7, hit=0, mob=0;
#define INP(nx,ny) ((nx)>=3&&(nx)<=5&&(ny)>=py0&&(ny)<=py0+2)
#define PR(nx,ny) do { if(init && INP(nx,ny)){di[9]++; palace_hit[rel] |= 1u << (((ny)-py0)*3+(nx)-3); hit=1;} }while(0)
        if(init && (t==0||t==5||t==1)) {
            majors++;
            if(color==0?y<=4:y>=5)di[12]++;
            if(color==0?y<=2:y>=7)di[13]++;
        }
#define TH_ADD(to) do { int _to = (to); if (b[_to] >= 0 && np < 720) { \
        pc[np] = color; pt[np] = t; ps[np] = _to; \
        qc[np] = b[_to] < 7 ? 0 : 1; qt[np] = b[_to] % 7; np++; } } while (0)
        if (t == 0) {            /* 车：停第一子 */
            for (int d = 0; d < 4; d++) {
                int nx = x, ny = y;
                for (;;) {
                    nx += DIRS[d][0]; ny += DIRS[d][1];
                    if (nx < 0 || nx > 8 || ny < 0 || ny > 9) break;
                    PR(nx,ny);
                     if (b[ny*9+nx] >= 0) { TH_ADD(ny*9+nx); if(init && (b[ny*9+nx]<7?0:1)!=color)mob++; break; }
                     if(init)mob++;
                }
            }
            if(init){di[0]+=mob; if(mob<=2)di[3]++; if(!pawn_file[color][x])di[pawn_file[color^1][x]?5:4]++;}
        } else if (t == 5) {     /* 炮：隔恰一架打架后第一子 */
            for (int d = 0; d < 4; d++) {
                int screen = -1, target = -1, nx = x, ny = y;
                for (;;) {
                    nx += DIRS[d][0]; ny += DIRS[d][1];
                    if (nx < 0 || nx > 8 || ny < 0 || ny > 9) break;
                    int to = ny*9+nx;
                    if(init){if(screen>=0)PR(nx,ny);else if(b[to]<0)mob++;}
                    if (b[to] < 0) continue;
                    if (screen < 0) screen = to;
                    else { target = to; break; }
                }
                if (screen < 0) { dense[rel*9+4]++; continue; }
                dense[rel*9 + ((b[screen] < 7 ? 0 : 1) == color ? 1 : 2)]++;
                if (target < 0) dense[rel*9+3]++;
                else {
                    TH_ADD(target);
                    if ((b[target] < 7 ? 0 : 1) != color) {
                        dense[rel*9+0]++;
                        if(init){mob++; if(INP(target%9,target/9))di[6]++; int qt0=b[target]%7;
                        if(qt0==0||qt0==1||qt0==5)di[7]++;
                        if(x==4&&DIRS[d][0]==0&&DIRS[d][1]==(color==0?-1:1))di[8]++;}
                    }
                }
            }
            if(init){di[1]+=mob; if(mob<=2)di[3]++;}
        } else if (t == 1) {     /* 马：腿先数（邻格口径），再走 */
            int blocked = 0;
            for (int d = 0; d < 4; d++) {
                int lx = x + DIRS[d][0], ly = y + DIRS[d][1];
                if (lx >= 0 && lx < 9 && ly >= 0 && ly < 10 &&
                    b[ly*9+lx] >= 0) blocked++;
            }
            dense[rel*9+5] += blocked;
            if (blocked >= 2) dense[rel*9+6]++;
            static const int KD[8][4] = {{1,-2,0,-1},{-1,-2,0,-1},
                {1,2,0,1},{-1,2,0,1},{2,-1,1,0},{2,1,1,0},
                {-2,1,-1,0},{-2,-1,-1,0}};
            for (int k = 0; k < 8; k++) {
                int nx = x + KD[k][0], ny = y + KD[k][1];
                if (nx < 0 || nx > 8 || ny < 0 || ny > 9) continue;
                if (b[(y+KD[k][3])*9 + (x+KD[k][2])] >= 0) continue;
                PR(nx,ny);
                if(init && (b[ny*9+nx]<0||(b[ny*9+nx]<7?0:1)!=color))mob++;
                TH_ADD(ny*9+nx);
            }
            if(init){di[2]+=mob;if(mob<=1)di[3]++;}
        } else if (t == 2) {     /* 象：看眼、不过河 */
            static const int BD[4][2] = {{2,2},{2,-2},{-2,2},{-2,-2}};
            int eyes = 0, alive = 0;
            for (int k = 0; k < 4; k++) {
                int nx = x + BD[k][0], ny = y + BD[k][1];
                if (nx < 0 || nx > 8 || ny < 0 || ny > 9) continue;
                if (color == 0 ? ny < 5 : ny > 4) continue;
                if (b[(y+BD[k][1]/2)*9 + (x+BD[k][0]/2)] >= 0) eyes++;
                else { alive++; TH_ADD(ny*9+nx); }
            }
            dense[rel*9+7] += eyes;
            if (!alive) dense[rel*9+8]++;
        } else if (t == 3) {     /* 仕：九宫斜 */
            static const int AD[4][2] = {{1,1},{1,-1},{-1,1},{-1,-1}};
            for (int k = 0; k < 4; k++) {
                int nx = x + AD[k][0], ny = y + AD[k][1];
                if (nx < 3 || nx > 5) continue;
                if (color == 0 ? (ny < 7 || ny > 9) : (ny < 0 || ny > 2))
                    continue;
                TH_ADD(ny*9+nx);
            }
        } else if (t == 4) {     /* 将：九宫直（照面不进攻击对） */
            for (int d = 0; d < 4; d++) {
                int nx = x + DIRS[d][0], ny = y + DIRS[d][1];
                if (nx < 3 || nx > 5) continue;
                if (color == 0 ? (ny < 7 || ny > 9) : (ny < 0 || ny > 2))
                    continue;
                TH_ADD(ny*9+nx);
            }
        } else {                 /* 兵：过河才横 */
            int ny = y + (color == 0 ? -1 : 1);
            if (ny >= 0 && ny < 10) { PR(x,ny); TH_ADD(ny*9+x); }
            if (color == 0 ? y <= 4 : y >= 5) {
                if (x > 0){ PR(x-1,y); TH_ADD(y*9+x-1); }
                if (x < 8){ PR(x+1,y); TH_ADD(y*9+x+1); }
            }
        }
if(init && hit)attackers[rel]++;
#undef TH_ADD
#undef PR
#undef INP
    }
    /* 将帅隔子稠密（照面 len==0 只留 gen_same_file，跟训练同） */
    if (king[0] >= 0 && king[1] >= 0 && king[0] % 9 == king[1] % 9) {
        int x = king[0] % 9, c = 0, who = -1;
        int y0 = king[0]/9 < king[1]/9 ? king[0]/9 : king[1]/9;
        int y1 = king[0]/9 < king[1]/9 ? king[1]/9 : king[0]/9;
        for (int y = y0 + 1; y < y1; y++)
            if (b[y*9+x] >= 0) { c++; who = b[y*9+x] < 7 ? 0 : 1; }
        dense[18] = 1;
        if (c == 1) { dense[19] = 1; dense[who == stm ? 20 : 21] = 1; }
        else if (c == 2) dense[22] = 1;
        else if (c >= 3) dense[23] = 1;
    }
    /* 有根：目标格被目标方任一子伪合法守着 */
    unsigned char defended[90] = {0};
    for (int i = 0; i < np; i++) if (pc[i] == qc[i]) defended[ps[i]] = 1;
    int n = 0;
    for (int pass = 0; pass < 2; pass++)   /* 先 T1 后 D1，照 prep.py 的 sp 顺序 */
        for (int i = 0; i < np; i++) {
            int rel = pc[i] == stm ? 0 : 1;
            if (pass == 0 && pc[i] != qc[i]) {
                int raw = ((rel*7 + pt[i])*7 + qt[i])*2 + defended[ps[i]];
                if (raw_mode) ids[n++] = raw;
                else if (qt[i] != 4 && g_th_t1_map[raw] >= 0)
                    ids[n++] = g_th_t1_map[raw];
            } else if (pass == 1 && pc[i] == qc[i]) {
                int raw = (rel*7 + pt[i])*7 + qt[i];
                if (raw_mode) ids[n++] = NN_T1_RAW + raw;
                else if (g_th_d1_map[raw] >= 0) ids[n++] = g_th_d1_map[raw];
            }
        }
    /* 旧24稠密权重不付攻势提取的钱;raw_mode是训练/对拍口径,恒算 */
    if(init){for(int rel=0;rel<2;rel++){int *d=dense+24+rel*14;d[10]=__builtin_popcount(palace_hit[rel]);d[11]=attackers[rel]>0?attackers[rel]-1:0;}dense[52]=1; dense[53]=majors;}
    return n;
}

/* 旁路分（红方视角咱分，未取整）。开关开着没威胁权重 = 程序错误，
 * 直接 abort——静默少算旁路打出来的天梯分没法解释。 */
static double nn_threat_eval_f(const signed char *b, int stm) {
    if (!g_threat_loaded) {
        fprintf(stderr, "NNUE: threat switch on but weights %s have no "
                        "threat block (need CQNN3)\n", g_nn_path);
        abort();
    }
    int ids[720], dense[NN_DENSE_RAW];
    int n = nn_threat_feats(b, stm, ids, dense, 0);
    g_th_evals++;
    double raw = g_th_bias;
    for (int i = 0; i < n; i++) raw += g_th_tsp[ids[i]];
    for (int i = 0; i < g_th_ndense; i++)
        raw += (double)g_th_tdn[i] *
               ((dense[g_th_dense_idx[i]] - g_th_mu[i]) / g_th_sd[i]);
    double score = raw * (double)g_nn_scale;   /* 行棋方咱分 */
    return stm == 1 ? -score : score;
}

/* 网络分（红方视角，咱分，未取整），全量路径。stm = 0 红 1 黑。 */
double nnue_eval_f(const signed char *b, int stm) {
    nn_require_weights("eval");
    float acc[2][NN_ACC];  /* [0]=红视角 [1]=黑视角 */
    nn_acc_full(b, acc);
    double s = nn_forward(acc, stm);
    if (g_threat_on) s += nn_threat_eval_f(b, stm);
    return s;
}

int nnue_eval(const signed char *b, int stm) {
    return nn_round(nnue_eval_f(b, stm));
}

/* ===================================================================
 * 增量累加器（第四十一轮还速度债，开关默认关，csearch 的
 * g_nnue_inc 管着；全量路径保留可对照）
 *
 * 做法是懒惰栈，不是落子就拷贝。落子钩子只记一笔账（这步动了
 * 哪个子、吃了哪个子），累加器本身拖到真有人要评估时才算：从
 * 最近一个算好的祖先层往下，一层层拷贝父层再加减这步的至多
 * 两个子。为什么必须懒：搜索里大量的 bd_make 根本走不到评估
 * ——合法性过滤每个候选着都落子试探一次，置换表命中的节点
 * 直接返回，qsfix 剪掉的吃子也不评估。急切拷贝等于给这些试探
 * 每人发一份 1KB 拷贝加 512 次浮点加减，增量省的钱能被试探
 * 吃光。懒惰版试探的代价是记三个整数，撤销后下一次落子直接
 * 覆写同一格。
 *
 * 安全论证，四条：
 * 1) 栈按 undo_sp（棋盘撤销栈深度）索引，不按搜索 ply。空着
 *    ply+1 但棋盘没动，undo_sp 不变，累加器本就该不变（特征里
 *    没有行棋方）；合法性试探、将军扫描、根复核则在 ply 不变
 *    时动棋盘。按 ply 索引这两类全会错位，按 undo_sp 索引它们
 *    压根不用特判。
 * 2) 棋盘只有 bd_set/bd_make/bd_unmake 三个改动点（cboard.c
 *    里 grep 过，B[] 的写全在这三处）。钩子挂在 bd_make 上，
 *    所以不存在"某条走子路径忘了更新"——搜索、qsearch、根
 *    迭代、根复核、cs_mate_threat、gen_legal/bd_has_legal 的
 *    试探走的都是同一个 bd_make。bd_set 让整栈作废，根局面由
 *    cs_root 显式全量刷新，作废状态下评估直接 abort，不静默
 *    拿旧棋盘的累加器凑数。
 * 3) 撤销不做浮点减法。unmake 只是退一格，兄弟着法把那层整
 *    层覆写，所以浮点误差只沿当前路径的深度累积（实战搜索
 *    路径至多几十步），跟搜过多少节点无关——搜一亿节点回来
 *    根层还是刷新时那个逐位不变的值。这也是为什么不需要定期
 *    刷新：误差的自变量是路径长，不是运行时间。
 * 4) 每层只从父层推导，账本（move/piece/cap）落子时由钩子当
 *    场记下，不回头从棋盘反推。撤销再落别的着，钩子先覆写账
 *    本并把该层标成未算，旧累加器没有被读到的机会。
 *
 * 误差如实说：float 加减不满足结合律，增量（父层 - 旧位 + 新位
 * - 被吃子）和全量（偏置起步按格升序）顺序不同，结果不是逐位
 * 相同，取整后偶尔能差 1 咱分。量级和选着影响见对拍报告，验
 * 证模式（nn_inc_verify）留在代码里，晋升门 preflight 可以在
 * 真搜索里逐次评估对拍。
 * =================================================================== */

#define NN_INC_LEVELS 1025   /* undo_sp 上限 1024（cboard 的撤销数组） */
static float g_inc_acc[NN_INC_LEVELS][2][NN_ACC];
static unsigned char g_inc_ok[NN_INC_LEVELS];
static struct { int move; signed char piece, cap; } g_inc_dirty[NN_INC_LEVELS];
static int g_inc_valid = 0;
static long long g_inc_makes = 0, g_inc_evals = 0, g_inc_levels = 0;

/* 验证模式计数（默认关；开着时每次增量评估都全量重算一遍对拍） */
static int g_inc_verify = 0;
static long long g_vf_evals = 0, g_vf_int_diff = 0;
static long long g_vf_gt01 = 0, g_vf_gt1 = 0;  /* |差|>0.01 / >0.1 咱分 */
static double g_vf_max = 0.0, g_vf_sum = 0.0;
static int g_vf_max_int = 0;

void nn_inc_invalidate(void) { g_inc_valid = 0; }

/* bd_make 的钩子：只记账，不算累加器。level = 落子后的 undo_sp。 */
void nn_inc_on_make(int level, int move, int piece, int cap) {
    g_inc_makes++;
    if (level < 1 || level >= NN_INC_LEVELS) {
        fprintf(stderr, "NNUE inc: level %d out of range\n", level);
        abort();
    }
    g_inc_dirty[level].move = move;
    g_inc_dirty[level].piece = (signed char)piece;
    g_inc_dirty[level].cap = (signed char)cap;
    g_inc_ok[level] = 0;
}

/* 根局面全量刷新（cs_root 在 bd_set 之后调用；测试回放同理）。
 * 深层 ok 标志不用清：每层被读之前必先经过本局面的 bd_make，
 * 钩子会把该层标成未算。 */
void nn_inc_refresh_root(const signed char *b) {
    nn_require_weights("inc refresh");
    nn_acc_full(b, g_inc_acc[0]);
    g_inc_ok[0] = 1;
    g_inc_valid = 1;
}

/* 把 level 层算出来：找到最近的已算祖先，逐层拷贝+加减至多两子。 */
static void nn_inc_ensure(int level) {
    if (g_inc_ok[level]) return;
    int a = level - 1;
    while (!g_inc_ok[a]) a--;   /* 根层刷新后恒已算，不会走过 0 */
    for (int L = a + 1; L <= level; L++) {
        int move = g_inc_dirty[L].move;
        int frm = move / 90, to = move % 90;
        int piece = g_inc_dirty[L].piece, cap = g_inc_dirty[L].cap;
        for (int v = 0; v < 2; v++) {
            const float *par = g_inc_acc[L - 1][v];
            float *acc = g_inc_acc[L][v];
            const float *wf = g_ft_w + (size_t)nn_feat[g_nn_version >= 2 ? 1 : 0][v][piece][frm] * NN_ACC;
            const float *wt = g_ft_w + (size_t)nn_feat[g_nn_version >= 2 ? 1 : 0][v][piece][to] * NN_ACC;
            if (cap >= 0) {
                const float *wc =
                    g_ft_w + (size_t)nn_feat[g_nn_version >= 2 ? 1 : 0][v][cap][to] * NN_ACC;
                for (int j = 0; j < NN_ACC; j++)
                    acc[j] = par[j] - wf[j] + wt[j] - wc[j];
            } else {
                for (int j = 0; j < NN_ACC; j++)
                    acc[j] = par[j] - wf[j] + wt[j];
            }
        }
        g_inc_ok[L] = 1;
        g_inc_levels++;
    }
}

/* 增量网络分（红方视角咱分，未取整）。b/level 是当前棋盘和它的
 * undo_sp——b 平时不读，只在验证模式下拿去全量对拍。 */
double nn_inc_eval_f(const signed char *b, int level, int stm) {
    if (!g_inc_valid) {
        fprintf(stderr, "NNUE inc: eval before root refresh "
                        "(bd_set without nn_inc_refresh_root?)\n");
        abort();
    }
    if (level < 0 || level >= NN_INC_LEVELS) {
        fprintf(stderr, "NNUE inc: level %d out of range\n", level);
        abort();
    }
    nn_require_weights("inc eval");
    g_inc_evals++;
    nn_inc_ensure(level);
    double s = nn_forward(g_inc_acc[level], stm);
    if (g_inc_verify) {
        float acc[2][NN_ACC];
        nn_acc_full(b, acc);
        double f = nn_forward(acc, stm);
        double d = s - f;
        if (d < 0) d = -d;
        g_vf_evals++;
        g_vf_sum += d;
        if (d > g_vf_max) g_vf_max = d;
        if (d > 0.01) g_vf_gt01++;
        if (d > 0.1) g_vf_gt1++;
        int di = nn_round(s) - nn_round(f);
        if (di < 0) di = -di;
        if (di) g_vf_int_diff++;
        if (di > g_vf_max_int) g_vf_max_int = di;
    }
    /* 威胁旁路不进增量栈：攻守对一步棋能变一大片，增量维护的账
     * 不划算，每次评估按子现算（速度账在 combo 报告）。验证模式
     * 上面对拍的是主干累加器，旁路两条路共用同一份现算，不掺和。 */
    if (g_threat_on) s += nn_threat_eval_f(b, stm);
    return s;
}

int nn_inc_eval(const signed char *b, int level, int stm) {
    return nn_round(nn_inc_eval_f(b, level, stm));
}

void nn_inc_set_verify(int on) { g_inc_verify = on; }

void nn_inc_counters(long long *makes, long long *evals, long long *levels) {
    *makes = g_inc_makes; *evals = g_inc_evals; *levels = g_inc_levels;
}

void nn_inc_reset_counters(void) {
    g_inc_makes = g_inc_evals = g_inc_levels = 0;
    g_vf_evals = g_vf_int_diff = g_vf_gt01 = g_vf_gt1 = 0;
    g_vf_max = g_vf_sum = 0.0;
    g_vf_max_int = 0;
}

/* out: evals, int_diff, gt0.01, gt0.1, max_int（整数）；dbl: max, sum */
void nn_inc_verify_stats(long long *out, double *dbl) {
    out[0] = g_vf_evals; out[1] = g_vf_int_diff;
    out[2] = g_vf_gt01; out[3] = g_vf_gt1; out[4] = g_vf_max_int;
    dbl[0] = g_vf_max; dbl[1] = g_vf_sum;
}
