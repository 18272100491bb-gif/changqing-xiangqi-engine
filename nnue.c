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
 * - float 不量化。第一版每次评估全量重算两个累加器，增量更新
 *   （NET_SPEC §4）留下轮——这是已知速度债，速度实测把账摆明面。
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>

#define NN_FEAT 1260
#define NN_ACC 128
#define NN_L1 32
#define NN_L2 32

/* CQNN1 头：8 字节 magic + int32x5 + float32，共 32 字节无填充。
 * 逐字段读，不靠 struct 对齐。 */
static float g_nn_scale = 0.0f;

static float *g_ft_w = NULL;   /* [NN_FEAT][NN_ACC]，特征主序（稀疏累加） */
static float *g_ft_b = NULL;   /* [NN_ACC] */
static float *g_l1_w = NULL;   /* [NN_L1][2*NN_ACC]，输出主序 */
static float *g_l1_b = NULL;
static float *g_l2_w = NULL;   /* [NN_L2][NN_L1] */
static float *g_l2_b = NULL;
static float *g_out_w = NULL;  /* [NN_L2] */
static float g_out_b = 0.0f;
static int g_nn_loaded = 0;
static char g_nn_path[512] = "";

/* 返回 0 成功；负数 = 拒绝加载（原因打 stderr），调用方必须当硬错误。
 * 同路径重复加载直接返回 0：比赛进程里红黑两臂交替走，每步调
 * best_move 都会声明自己要的权重路径，不能每步真读一遍盘。 */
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
    if (memcmp(magic, "CQNN1\0\0\0", 8) != 0 || iv[0] != 1) {
        fprintf(stderr, "NNUE: bad magic/version in %s (want CQNN1 v1)\n",
                path);
        fclose(f); return -3;
    }
    if (iv[1] != NN_FEAT || iv[2] != NN_ACC || iv[3] != NN_L1 ||
        iv[4] != NN_L2) {
        fprintf(stderr,
                "NNUE: dims %d/%d/%d/%d != compiled %d/%d/%d/%d in %s. "
                "Refusing (recompile with new dims, do not guess).\n",
                iv[1], iv[2], iv[3], iv[4],
                NN_FEAT, NN_ACC, NN_L1, NN_L2, path);
        fclose(f); return -4;
    }
    if (!(scale > 0.0f) || !isfinite(scale)) {
        fprintf(stderr, "NNUE: bad out_scale in %s\n", path);
        fclose(f); return -5;
    }
    size_t counts[7] = {
        (size_t)NN_FEAT * NN_ACC, NN_ACC,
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
    strncpy(g_nn_path, path, sizeof(g_nn_path) - 1);
    g_nn_path[sizeof(g_nn_path) - 1] = 0;
    g_nn_loaded = 1;
    return 0;
}

int nnue_is_loaded(void) { return g_nn_loaded; }

/* 黑视角格号：只翻 y（NET_SPEC §2）。 */
static int nn_sq_black[90];
static int nn_sq_ready = 0;
static void nn_sq_init(void) {
    for (int i = 0; i < 90; i++) nn_sq_black[i] = (9 - i / 9) * 9 + i % 9;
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

/* 网络分（红方视角，咱分，未取整）。stm = 行棋方，0 红 1 黑。
 * 没加载权重时调用是程序错误：直接 abort，不许静默回退旧评估——
 * 开关开着却在用旧评估打比赛，正是验明正身那套要治的病。 */
double nnue_eval_f(const signed char *b, int stm) {
    if (!g_nn_loaded) {
        fprintf(stderr, "NNUE: eval called with no weights loaded\n");
        abort();
    }
    if (!nn_sq_ready) nn_sq_init();
    const int *sqb = nn_sq_black;
    float acc[2][NN_ACC];  /* [0]=红视角 [1]=黑视角 */
    memcpy(acc[0], g_ft_b, sizeof(acc[0]));
    memcpy(acc[1], g_ft_b, sizeof(acc[1]));
    for (int i = 0; i < 90; i++) {
        int p = b[i];
        if (p < 0) continue;
        int type = p % 7;
        int red_piece = p < 7;
        /* 红视角：红子 rel=0，黑子 rel=1，格号原样；
         * 黑视角：rel 对调，格号经 flip 变换。 */
        int fr = (((red_piece ? 0 : 1) * 7) + type) * 90 + i;
        int fb = (((red_piece ? 1 : 0) * 7) + type) * 90 + sqb[i];
        const float *wr = g_ft_w + (size_t)fr * NN_ACC;
        const float *wb = g_ft_w + (size_t)fb * NN_ACC;
        for (int j = 0; j < NN_ACC; j++) acc[0][j] += wr[j];
        for (int j = 0; j < NN_ACC; j++) acc[1][j] += wb[j];
    }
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

int nnue_eval(const signed char *b, int stm) {
    double s = nnue_eval_f(b, stm);
    /* 夹住别撞上搜索的绝杀分（-100000+ply）和 INF：训练再离谱
     * 也不能让静态分冒充绝杀。±20000 咱分远超正常局面（车=900）。 */
    if (s > 20000.0) s = 20000.0;
    if (s < -20000.0) s = -20000.0;
    /* 手写四舍五入（.5 远离零）：构建命令没带 -lm，别给链接添依赖 */
    return (int)(s >= 0.0 ? s + 0.5 : s - 0.5);
}
