/* 第三十六轮 C 全量热循环移植 · 第二阶段：搜索主循环进 C。
 *
 * 语义基准 = engine_v516r.py 逐行照搬（search / qsearch / 置换表 /
 * 杀手 / 历史 / 空着裁剪 / LMR / 根迭代加深 / _root_select /
 * _mate_threat / _root_move_value）。等价标准两层：
 *  1) 固定深度、关时钟：nodes / best / score 与 Python 逐位一致；
 *  2) 时间层：max_nodes 中止在与 Python 相同的检查点
 *     （search/qsearch 入口、nodes 是 2048 的倍数处）触发，
 *     中止后部分迭代整组丢弃、复核回滚，与插桩 Python 对拍。
 *
 * 照搬要点（与 Python 的对应关系，逐项核对过）：
 * - 着法排序：_order 的 scored 元组 (-sc, frm, to) 升序排序——
 *   分数降序、同分按 frm 升序、再 to 升序（元组全序，无并列）。
 *   简报写的"原始序号破平局"与代码不符，以代码为准（报告记档）。
 * - 根迭代间 ordered 重排：sorted(scores, key=-score) 是稳定排序，
 *   同分保持上一迭代的搜索顺序——C 侧用 (score 降序, 原序号) 实现。
 * - _root_select 的 cands 同样是稳定排序取前 8；pick 的 min 键
 *   (threat, -score, ord) 中 ord 是 cands 内序号。
 * - 更新最佳一律严格 >（search 主循环、根迭代、qsearch 的 alpha
 *   更新 >、beta 截断 >=），fail-hard 点（NMP 返回 beta、qsearch
 *   返回 beta/alpha）与 fail-soft 点（search 返回 best）原样保留。
 * - TT 定长表（1<<19）：probe 命中才用；store 的深度优先替换规则
 *   （异键且存量更深则不覆盖、同键无条件覆盖、空位计数）原样。
 * - killers：每 ply 至多 2 个，已在表中则不挪位（Python 原样：
 *   只在不在表中时 insert(0) 并截断到 2）；history 在截断时
 *   无条件 += depth*depth（仅非吃子截断）。
 * - history/killers 在每次 best_move 入口清空（连同 TT occ 与
 *   nodes），与 v5.16r 的"每步清表、迭代内持久"时机一致。
 * - 负数除法/取模：Python 侧出现处（tt move 的 //90 %90、
 *   VALP//10）操作数均非负，C 的 / % 同义。
 * - qsearch 死剪枝（落子前测守备、恒假）**原样保留**（bug 兼容
 *   移植）：条件逐字照搬，行为与 Python 一致（永不触发）；修复版
 *   在 engine_v529.py 以独立开关留存，不混入本移植。
 * - is_attacked 不含仕象攻击（含飞将），同 cboard.c。
 * - Zobrist 表由 gen_zobrist_tables.py 从 Python 导出（同种子
 *   Random(20261215)），增量哈希与 Python 逐位一致。
 *
 * 棋盘/着法层直接包含 cboard.c（常驻棋盘 B、attacked、gen_pseudo2、
 * bd_make/bd_unmake）；评估调用 eval_c.c 的 eval_board(B)。
 */
#include <stdint.h>
#include <string.h>
#include <time.h>
#include "zobrist_tables.h"
#include "eval_tables.h"
#include "cboard.c"

extern int eval_board(const signed char *b);

/* 第三十七轮开关（默认全关 = 第三十六轮定版语义，逐位不变）：
 * g_tmfix   线 2 限时模式修复包（回收半截迭代 / 预算比例 / 软停止系数）；
 * g_qsfix   线 3① qsearch 死剪枝改落子后测（v5.29 语义）；
 * g_lazyeval 线 3② qsearch stand-pat 惰性评估（cheap=子力+PST，
 *           仅截断侧，裕度 TM_LAZY_MARGIN）。
 * TM_FRAC / TM_COEF 为线 2 实测后写死的值（测量方法见 round37 预注册：
 * 复核耗时 p95 占比 + 迭代耗时比中位数，遥测 73 局面 @6s 基线口径）。 */
#define TM_FRAC 0.82
#define TM_COEF 2.5
#define TM_LAZY_MARGIN 400
static int g_tmfix = 0, g_qsfix = 0, g_lazyeval = 0;
static int g_salvaged = 0;
static long long g_qsfix_trig = 0;
static long long g_lazy_skip = 0, g_lazy_tot = 0;
static long long g_lazy_hist[6] = {0, 0, 0, 0, 0, 0}; /* |full-cheap| 分桶 */
static double g_main_end_frac = -1.0;
static double g_iter_times[128];
static int g_iter_n = 0;

void cs_set_flags(int tmfix, int qsfix, int lazyeval) {
    g_tmfix = tmfix; g_qsfix = qsfix; g_lazyeval = lazyeval;
}
int cs_last_salvaged(void) { return g_salvaged; }
double cs_last_main_frac(void) { return g_main_end_frac; }
int cs_iter_times(double *out, int max) {
    int n = g_iter_n < max ? g_iter_n : max;
    for (int i = 0; i < n; i++) out[i] = g_iter_times[i];
    return g_iter_n;
}
void cs_counters(long long *qs, long long *ls, long long *lt,
                 long long *hist) {
    *qs = g_qsfix_trig; *ls = g_lazy_skip; *lt = g_lazy_tot;
    for (int i = 0; i < 6; i++) hist[i] = g_lazy_hist[i];
}

/* cheap 评估：仅子力+PST（BASE 表红黑分表，红视角做差）。 */
static int eval_cheap(void) {
    int s = 0;
    for (int i = 0; i < 90; i++) {
        signed char p = B[i];
        if (p == EMPTY) continue;
        if (p < 7) s += BASE[p][i];
        else s -= BASE[p][i];
    }
    return s;
}

#define INF 1000000000
#define TT_SIZE (1 << 19)
#define MAXPLY 1024
#define MAXMV 512

static const int VALP_T[7] = {900, 450, 200, 200, 100000, 450, 100};
#define TYPEOF(p) ((p) % 7)
#define ISBIGT(t) ((t) == 0 || (t) == 1 || (t) == 5)

/* ---------------- 状态 ---------------- */
static uint64_t tt_keys[TT_SIZE];
static int32_t tt_scores[TT_SIZE];
static int16_t tt_moves[TT_SIZE];
static uint8_t tt_depths[TT_SIZE], tt_flags[TT_SIZE], tt_occ[TT_SIZE];
static long tt_count = 0;
static int killers_mv[MAXPLY][2];
static int killers_n[MAXPLY];
static int64_t history_tbl[2][90][90];
static int pseudo_buf[MAXPLY + 8][MAXMV];
static int moves_buf[MAXPLY + 8][MAXMV];
static int ord_buf[MAXPLY + 8][MAXMV];
static int mt_a[MAXMV], mt_b[MAXMV], mt_ps[MAXMV];
static long long g_nodes = 0;
static int g_aborted = 0;
static long long g_max_nodes = 0;      /* >0 时启用节点数中止（确定性） */
static int g_deadline_set = 0;
static double g_deadline = 0.0;
static char seen_fens[600][100];
static int seen_n = 0;

static double now_s(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec + ts.tv_nsec * 1e-9;
}

static int abort_check(void) {
    if (g_max_nodes > 0 && g_nodes >= g_max_nodes) return 1;
    if (g_deadline_set && now_s() > g_deadline) return 1;
    return 0;
}

/* ---------------- 着法生成（_legal_filter 对应） ---------------- */
static int far_off(int frm, int to, int kp) {
    int kx = kp % 9, ky = kp / 9;
    int fx = frm % 9, fy = frm / 9, tx = to % 9, ty = to / 9;
    int far = (fx != kx && fy != ky &&
               !(abs(fx - kx) <= 1 && abs(fy - ky) <= 1));
    int off = (tx != kx && ty != ky);
    return far && off;
}

static int gen_legal(int color, int checked, int captures_only,
                     int *out, int *scratch) {
    int kp = king_sq(color);
    if (kp < 0) return 0;
    int n = gen_pseudo2(color, captures_only, scratch);
    int o = 0;
    for (int i = 0; i < n; i++) {
        int move = scratch[i];
        int frm = move / 90, to = move % 90;
        if (B[to] == 4 || B[to] == 11) continue;
        if (!checked && frm != kp && far_off(frm, to, kp)) {
            out[o++] = move;
            continue;
        }
        bd_make(move);
        int nkp = (frm == kp) ? to : kp;
        if (!attacked(B, nkp, color ^ 1)) out[o++] = move;
        bd_unmake();
    }
    return o;
}

/* ---------------- 排序（_order 对应） ---------------- */
typedef struct { long long sc; int frm, to, packed; } Scored;

static int scored_cmp(const void *a, const void *b) {
    const Scored *x = (const Scored *)a, *y = (const Scored *)b;
    if (x->sc != y->sc) return x->sc > y->sc ? -1 : 1;   /* -sc 升序 */
    if (x->frm != y->frm) return x->frm < y->frm ? -1 : 1;
    if (x->to != y->to) return x->to < y->to ? -1 : 1;
    return 0;
}

static void order_into(const int *moves, int n, int color, int ply,
                       int tt_move, int *out) {
    Scored buf[MAXMV];
    for (int i = 0; i < n; i++) {
        int packed = moves[i];
        int frm = packed / 90, to = packed % 90;
        signed char cap = B[to];
        long long sc;
        if (packed == tt_move) {
            sc = 10000000;
        } else if (cap != EMPTY) {
            int vt = TYPEOF(cap), mt = TYPEOF(B[frm]);
            sc = 100000 + 10LL * VALP_T[vt] - VALP_T[mt] / 10;
            if (VALP_T[vt] <= 60 && (mt == 0 || mt == 5)) sc -= 150;
            if ((vt == 2 || vt == 3) && (mt == 0 || mt == 5)) {
                int ty = to / 9;
                if ((color == 0 && ty <= 2) || (color == 1 && ty >= 7))
                    sc -= 260;
            }
        } else if (ply < MAXPLY &&
                   ((killers_n[ply] > 0 && killers_mv[ply][0] == packed) ||
                    (killers_n[ply] > 1 && killers_mv[ply][1] == packed))) {
            sc = 90000;
        } else {
            sc = history_tbl[color][frm][to];
        }
        buf[i].sc = sc; buf[i].frm = frm; buf[i].to = to;
        buf[i].packed = packed;
    }
    qsort(buf, n, sizeof(Scored), scored_cmp);
    for (int i = 0; i < n; i++) out[i] = buf[i].packed;
}

/* ---------------- 置换表 ---------------- */
static int tt_probe(uint64_t h, int *ed, int *ev, int *eflag, int *emove) {
    uint64_t idx = h & (TT_SIZE - 1);
    if (tt_occ[idx] && tt_keys[idx] == h) {
        *ed = tt_depths[idx];
        *ev = tt_scores[idx];
        *eflag = tt_flags[idx];
        *emove = tt_moves[idx];
        return 1;
    }
    return 0;
}

static void tt_store(uint64_t h, int depth, int val, int flag, int bestm) {
    uint64_t idx = h & (TT_SIZE - 1);
    if (!tt_occ[idx]) {
        tt_occ[idx] = 1;
        tt_count++;
    } else if (tt_keys[idx] != h && tt_depths[idx] > depth) {
        return;
    }
    tt_keys[idx] = h;
    tt_scores[idx] = val;
    tt_depths[idx] = (uint8_t)depth;
    tt_flags[idx] = (uint8_t)flag;
    tt_moves[idx] = (int16_t)bestm;
}

/* ---------------- 搜索 ---------------- */
static int cs_search(int color, int depth, int alpha, int beta, int ply,
                     uint64_t h, int big_r, int big_b);
static int cs_qsearch(int color, int alpha, int beta, int ply, int checked);

static int cs_search(int color, int depth, int alpha, int beta, int ply,
                     uint64_t h, int big_r, int big_b) {
    g_nodes++;
    if ((g_nodes & 2047) == 0 && abort_check()) {
        g_aborted = 1;
        return 0;
    }
    int opp = color ^ 1;
    int checked = bd_in_check(color);
    if (depth == 0 && ply > 0) {
        if (checked && ply < 64) {
            depth = 1;
        } else {
            if (!bd_has_legal(color, checked)) return -100000 + ply;
            return cs_qsearch(color, alpha, beta, ply, checked);
        }
    }
    int alpha0 = alpha;
    int tt_move = -1;
    if (ply > 0) {
        int ed, ev, eflag, emove;
        if (tt_probe(h, &ed, &ev, &eflag, &emove)) {
            tt_move = emove;
            if (ed >= depth) {
                if (eflag == 0) return ev;
                if (eflag == 1 && ev >= beta) return ev;
                if (eflag == 2 && ev <= alpha) return ev;
            }
        }
    }
    /* 空着裁剪（同 Python 条件） */
    if (depth >= 3 && ply > 0 && beta < 90000 && !checked) {
        int big = (color == 0) ? big_r : big_b;
        if (big >= 3) {
            int static_ = eval_board(B) * (color == 0 ? 1 : -1);
            if (static_ >= beta) {
                int val = -cs_search(opp, depth - 3, -beta, -beta + 1,
                                     ply + 1, h ^ ZOB_SIDE, big_r, big_b);
                if (g_aborted) return 0;
                if (val >= beta) return beta;
            }
        }
    }
    int *mv = moves_buf[ply];
    int *ord = ord_buf[ply];
    int n = gen_legal(color, checked, 0, mv, pseudo_buf[ply]);
    if (n == 0) return -100000 + ply;
    order_into(mv, n, color, ply, tt_move, ord);
    int best = -INF, bestm = mv[0];
    for (int i = 0; i < n; i++) {
        int move = ord[i];
        int frm = move / 90, to = move % 90;
        signed char piece = B[frm], cap = B[to];
        bd_make(move);
        uint64_t nh = h ^ ZOB_SIDE ^ ZOB[piece][frm] ^ ZOB[piece][to];
        int nbr = big_r, nbb = big_b;
        if (cap != EMPTY) {
            nh ^= ZOB[cap][to];
            if (ISBIGT(TYPEOF(cap))) {
                if (cap < 7) nbr--; else nbb--;
            }
        }
        int val;
        if (i == 0) {
            val = -cs_search(opp, depth - 1, -beta, -alpha, ply + 1,
                             nh, nbr, nbb);
        } else {
            if (i >= 6 && depth >= 3 && cap == EMPTY && ply > 0)
                val = -cs_search(opp, depth - 2, -alpha - 1, -alpha,
                                 ply + 1, nh, nbr, nbb);
            else
                val = -cs_search(opp, depth - 1, -alpha - 1, -alpha,
                                 ply + 1, nh, nbr, nbb);
            if (!g_aborted && alpha < val && val < beta)
                val = -cs_search(opp, depth - 1, -beta, -alpha,
                                 ply + 1, nh, nbr, nbb);
        }
        bd_unmake();
        if (g_aborted) return 0;
        if (val > best) { best = val; bestm = move; }
        if (best > alpha) alpha = best;
        if (alpha >= beta) {
            if (cap == EMPTY) {
                if (ply < MAXPLY) {
                    int kn = killers_n[ply];
                    if (!((kn > 0 && killers_mv[ply][0] == move) ||
                          (kn > 1 && killers_mv[ply][1] == move))) {
                        if (kn > 1) kn = 1;
                        for (int k = kn; k > 0; k--)
                            killers_mv[ply][k] = killers_mv[ply][k - 1];
                        killers_mv[ply][0] = move;
                        killers_n[ply] = kn + 1 > 2 ? 2 : kn + 1;
                    }
                    history_tbl[color][frm][to] += (long long)depth * depth;
                }
            }
            break;
        }
    }
    int flag = (best <= alpha0) ? 2 : (best >= beta ? 1 : 0);
    tt_store(h, depth, best, flag, bestm);
    return best;
}

static int cs_qsearch(int color, int alpha, int beta, int ply, int checked) {
    g_nodes++;
    if ((g_nodes & 2047) == 0 && abort_check()) {
        g_aborted = 1;
        return 0;
    }
    int opp = color ^ 1;
    if (checked < 0) checked = bd_in_check(color);
    int *mv = moves_buf[ply];
    int *ord = ord_buf[ply];
    if (checked) {
        int n = gen_legal(color, 1, 0, mv, pseudo_buf[ply]);
        if (n == 0) return -100000 + ply;
        if (ply > 24) return eval_board(B) * (color == 0 ? 1 : -1);
        order_into(mv, n, color, ply, -1, ord);
        for (int i = 0; i < n; i++) {
            int move = ord[i];
            bd_make(move);
            int val = -cs_qsearch(opp, -beta, -alpha, ply + 1, -1);
            bd_unmake();
            if (g_aborted) return 0;
            if (val >= beta) return beta;
            if (val > alpha) alpha = val;
        }
        return alpha;
    }
    int stand;
    if (g_lazyeval) {
        int cheap = eval_cheap() * (color == 0 ? 1 : -1);
        g_lazy_tot++;
        if (cheap - TM_LAZY_MARGIN >= beta) {
            g_lazy_skip++;
            return beta;
        }
        stand = eval_board(B) * (color == 0 ? 1 : -1);
        int d = stand - cheap;
        if (d < 0) d = -d;
        g_lazy_hist[d < 100 ? 0 : d < 250 ? 1 : d < 400 ? 2 :
                    d < 650 ? 3 : d < 850 ? 4 : 5]++;
    } else {
        stand = eval_board(B) * (color == 0 ? 1 : -1);
    }
    if (stand >= beta) return beta;
    if (stand > alpha) alpha = stand;
    if (ply > 24) return alpha;
    int n = gen_legal(color, checked, 1, mv, pseudo_buf[ply]);
    order_into(mv, n, color, ply, -1, ord);
    for (int i = 0; i < n; i++) {
        int move = ord[i];
        int frm = move / 90, to = move % 90;
        signed char cap = B[to];
        signed char piece = B[frm];
        if (stand + VALP_T[TYPEOF(cap)] + 200 < alpha) continue;
        int val;
        if (g_qsfix) {
            /* 第三十七轮线 3①：落子后测守备（v5.29 语义逐字）——
             * 大子吃小子、落点被对方攻击且无己方支援才跳过。 */
            bd_make(move);
            if (VALP_T[TYPEOF(piece)] > VALP_T[TYPEOF(cap)] + 150 &&
                attacked(B, to, opp) && !attacked(B, to, color)) {
                g_qsfix_trig++;
                bd_unmake();
                continue;
            }
            val = -cs_qsearch(opp, -beta, -alpha, ply + 1, -1);
            bd_unmake();
        } else {
            /* 死剪枝原样保留（bug 兼容）：落子前测，第三合取恒假，
             * 与 Python 行为逐字一致（永不触发）。 */
            if (VALP_T[TYPEOF(B[frm])] > VALP_T[TYPEOF(cap)] + 150 &&
                attacked(B, to, opp) && !attacked(B, to, color))
                continue;
            bd_make(move);
            val = -cs_qsearch(opp, -beta, -alpha, ply + 1, -1);
            bd_unmake();
        }
        if (g_aborted) return 0;
        if (val >= beta) return beta;
        if (val > alpha) alpha = val;
    }
    return alpha;
}

/* ---------------- 根选着层 ---------------- */
static int cs_mate_threat(int color) {
    int opp = color ^ 1;
    int worst = 0;
    int n = gen_legal(opp, bd_in_check(opp), 0, mt_a, mt_ps);
    for (int i = 0; i < n; i++) {
        bd_make(mt_a[i]);
        if (bd_in_check(color)) {
            int r = gen_legal(color, 1, 0, mt_b, mt_ps);
            if (r == 0) {
                bd_unmake();
                return 2;
            }
            if (r == 1) worst = 1;
        }
        bd_unmake();
    }
    return worst;
}

static int seen_has(const char *fen) {
    for (int i = 0; i < seen_n; i++)
        if (strcmp(seen_fens[i], fen) == 0) return 1;
    return 0;
}

/* 返回 1 表示中途中止（Python 的 TimeoutError 路径）。 */
static int cs_root_move_value(int color, int move, int depth, uint64_t h0,
                              int big_r, int big_b, int *out_val) {
    int opp = color ^ 1;
    int frm = move / 90, to = move % 90;
    signed char piece = B[frm], cap = B[to];
    bd_make(move);
    uint64_t nh = h0 ^ ZOB_SIDE ^ ZOB[piece][frm] ^ ZOB[piece][to];
    int nbr = big_r, nbb = big_b;
    if (cap != EMPTY) {
        nh ^= ZOB[cap][to];
        if (ISBIGT(TYPEOF(cap))) {
            if (cap < 7) nbr--; else nbb--;
        }
    }
    int val = -cs_search(opp, depth - 1, -INF, INF, 1, nh, nbr, nbb);
    if (!g_aborted && seen_n > 0 && val > -50) {
        char fen[100];
        bd_fen(opp, fen);
        if (seen_has(fen)) val -= 400;
    }
    bd_unmake();
    if (g_aborted) return 1;
    *out_val = val;
    return 0;
}

typedef struct {
    int move, score, threat, ord, exact, has_exact;
} Cand;

typedef struct {
    int ran, mate_scan_worst, tie_group, rechecked, deepened, aborted, band;
} RootStats;

static RootStats g_rs;

static void cs_root_select(int color, const int *rs_scores,
                           const int *rs_moves, int rs_n, uint64_t h0,
                           int big_r, int big_b, int completed,
                           double t_start, double time_limit,
                           int *out_move, int *out_score) {
    /* cands = sorted(_root_scores, key=-score)[:8]，稳定排序 */
    int idx[MAXMV];
    for (int i = 0; i < rs_n; i++) idx[i] = i;
    for (int i = 1; i < rs_n; i++) {           /* 插入排序 = 稳定 */
        int k = idx[i], j = i - 1;
        while (j >= 0 && rs_scores[idx[j]] < rs_scores[k]) {
            idx[j + 1] = idx[j];
            j--;
        }
        idx[j + 1] = k;
    }
    int nc = rs_n < 8 ? rs_n : 8;
    Cand info[8];
    for (int i = 0; i < nc; i++) {
        info[i].move = rs_moves[idx[i]];
        info[i].score = rs_scores[idx[i]];
        info[i].ord = i;
        info[i].has_exact = 0;
        info[i].exact = 0;
        bd_make(info[i].move);
        info[i].threat = cs_mate_threat(color);
        bd_unmake();
    }
    int pool[8], np = 0;
    for (int i = 0; i < nc; i++)
        if (info[i].threat < 2) pool[np++] = i;
    if (np == 0) {
        for (int i = 0; i < nc; i++) pool[np++] = i;
    }
    int top = info[pool[0]].score;
    for (int i = 1; i < np; i++)
        if (info[pool[i]].score > top) top = info[pool[i]].score;
    int group[8], ng = 0;
    for (int i = 0; i < np; i++)
        if (info[pool[i]].score >= top - 10) group[ng++] = pool[i];
    int rechecked = 0, deepened = 0, aborted = 0;
    if (ng > 1 && completed >= 2) {
        int saved_set = g_deadline_set;
        double saved_dl = g_deadline;
        g_deadline_set = time_limit > 0;
        g_deadline = t_start + time_limit;
        int ok = 1;
        for (int gi = 0; gi < ng && ok; gi++) {
            int v;
            if (cs_root_move_value(color, info[group[gi]].move, completed,
                                   h0, big_r, big_b, &v)) {
                ok = 0;
            } else {
                info[group[gi]].exact = v;
                info[group[gi]].has_exact = 1;
                rechecked++;
            }
        }
        if (ok) {
            int t2 = info[group[0]].exact;
            for (int gi = 1; gi < ng; gi++)
                if (info[group[gi]].exact > t2) t2 = info[group[gi]].exact;
            int tied[8], nt = 0;
            for (int gi = 0; gi < ng; gi++)
                if (info[group[gi]].exact >= t2 - 10) tied[nt++] = group[gi];
            if (nt > 1 && nt <= 4) {
                for (int ti = 0; ti < nt && ok; ti++) {
                    int v;
                    if (cs_root_move_value(color, info[tied[ti]].move,
                                           completed + 1, h0, big_r, big_b,
                                           &v)) {
                        ok = 0;
                    } else {
                        info[tied[ti]].exact = v;
                        deepened++;
                    }
                }
            }
        }
        g_deadline_set = saved_set;
        g_deadline = saved_dl;
        if (ok) {
            for (int gi = 0; gi < ng; gi++)
                if (info[group[gi]].has_exact)
                    info[group[gi]].score = info[group[gi]].exact;
        } else {
            aborted = 1;
            rechecked = deepened = 0;
        }
    }
    int best_score = info[pool[0]].score;
    for (int i = 1; i < np; i++)
        if (info[pool[i]].score > best_score)
            best_score = info[pool[i]].score;
    int band[8], nb = 0;
    for (int i = 0; i < np; i++)
        if (info[pool[i]].score >= best_score - 10) band[nb++] = pool[i];
    int pick = band[0];
    for (int i = 1; i < nb; i++) {
        Cand *c = &info[band[i]], *p = &info[pick];
        if (c->threat < p->threat ||
            (c->threat == p->threat &&
             (c->score > p->score ||
              (c->score == p->score && c->ord < p->ord))))
            pick = band[i];
    }
    g_rs.ran = 1;
    g_rs.mate_scan_worst = info[pick].threat;
    g_rs.tie_group = ng;
    g_rs.rechecked = rechecked;
    g_rs.deepened = deepened;
    g_rs.aborted = aborted;
    g_rs.band = nb;
    *out_move = info[pick].move;
    *out_score = info[pick].score;
}

/* ---------------- 对外接口 ---------------- */
void cs_seen_clear(void) { seen_n = 0; }

void cs_seen_add(const char *fen) {
    if (seen_n < 600) {
        strncpy(seen_fens[seen_n], fen, 99);
        seen_fens[seen_n][99] = 0;
        seen_n++;
    }
}

void cs_reset(void) {
    memset(tt_occ, 0, TT_SIZE);
    tt_count = 0;
    memset(killers_n, 0, sizeof(killers_n));
    memset(history_tbl, 0, sizeof(history_tbl));
    g_nodes = 0;
    g_aborted = 0;
    g_qsfix_trig = 0;
    g_lazy_skip = 0;
    g_lazy_tot = 0;
    for (int i = 0; i < 6; i++) g_lazy_hist[i] = 0;
}

/* best_move 的搜索部分（开局库由 Python 包装层处理，时机与 Python
 * 一致：清表 → 合法着 → 书 → 本函数）。board 为 90 格编码。
 * time_limit<=0 表示不限时；max_nodes>0 启用确定性节点中止。
 * 返回 1 表示有合法着（out_* 有效），0 表示无合法着。 */
int cs_root(const signed char *board, int color, int depth_cap,
            double time_limit, int mate_scan, long long max_nodes,
            int *out_move, int *out_score, long long *out_nodes,
            int *out_completed, long *out_tt_count, int *out_scan_ran,
            int *out_scan_worst, int *out_tie, int *out_rechecked,
            int *out_deepened, int *out_recheck_aborted, int *out_band) {
    bd_set(board);
    g_max_nodes = max_nodes;
    g_rs.ran = 0;
    int moves[MAXMV];
    int n = gen_legal(color, bd_in_check(color), 0, moves, pseudo_buf[MAXPLY]);
    if (n == 0) {
        *out_move = -1;
        *out_score = -100000;
        *out_nodes = 0;
        *out_completed = 0;
        *out_tt_count = 0;
        *out_scan_ran = 0;
        return 0;
    }
    uint64_t h0 = bd_zobrist(color);
    int big_r = 0, big_b = 0;
    for (int i = 0; i < 90; i++) {
        signed char p = B[i];
        if (p != EMPTY && ISBIGT(TYPEOF(p))) {
            if (p < 7) big_r++; else big_b++;
        }
    }
    int ordered[MAXMV];
    order_into(moves, n, color, 0, -1, ordered);
    int bestm = ordered[0], best = -INF;
    double t_start = now_s();
    double main_budget = time_limit;
    if (time_limit > 0 && mate_scan)
        main_budget = time_limit * (g_tmfix ? TM_FRAC : 0.72);
    g_deadline_set = time_limit > 0;
    g_deadline = t_start + main_budget;
    int completed = 0;
    g_salvaged = 0;
    g_iter_n = 0;
    g_main_end_frac = -1.0;
    int rs_scores[MAXMV], rs_moves[MAXMV], rs_n = 0;
    int opp = color ^ 1;
    for (int d = 1; d <= depth_cap; d++) {
        double iter_t0 = now_s();
        int alpha = -INF, cur_best = -INF, cur_m = ordered[0];
        int sc_scores[MAXMV], sc_moves[MAXMV], sn = 0;
        int iter_aborted = 0;
        for (int i = 0; i < n; i++) {
            int move = ordered[i];
            int frm = move / 90, to = move % 90;
            signed char piece = B[frm], cap = B[to];
            bd_make(move);
            uint64_t nh = h0 ^ ZOB_SIDE ^ ZOB[piece][frm] ^ ZOB[piece][to];
            int nbr = big_r, nbb = big_b;
            if (cap != EMPTY) {
                nh ^= ZOB[cap][to];
                if (ISBIGT(TYPEOF(cap))) {
                    if (cap < 7) nbr--; else nbb--;
                }
            }
            int val = -cs_search(opp, d - 1, -INF, -alpha, 1, nh, nbr, nbb);
            if (!g_aborted && seen_n > 0 && val > -50) {
                char fen[100];
                bd_fen(opp, fen);
                if (seen_has(fen)) val -= 400;
            }
            bd_unmake();
            if (g_aborted) { iter_aborted = 1; break; }
            sc_scores[sn] = val;
            sc_moves[sn] = move;
            sn++;
            if (val > cur_best) { cur_best = val; cur_m = move; }
            if (cur_best > alpha) alpha = cur_best;
        }
        if (iter_aborted) {
            /* 第三十七轮线 2①（tmfix）：半截迭代已完整搜完 ≥1 个
             * 根着法（首个即上一迭代 PV 着法）时采纳其根分数与
             * 最佳着法，不再整组丢弃；completed 记该迭代深度。 */
            if (g_tmfix && sn >= 1) {
                bestm = cur_m;
                best = cur_best;
                completed = d;
                rs_n = sn;
                for (int i = 0; i < sn; i++) {
                    rs_scores[i] = sc_scores[i];
                    rs_moves[i] = sc_moves[i];
                }
                g_salvaged = 1;
            }
            break;
        }
        bestm = cur_m;
        best = cur_best;
        completed = d;
        if (g_iter_n < 128)
            g_iter_times[g_iter_n++] = now_s() - iter_t0;
        rs_n = sn;
        for (int i = 0; i < sn; i++) {
            rs_scores[i] = sc_scores[i];
            rs_moves[i] = sc_moves[i];
        }
        /* ordered 按 -score 稳定重排（同分保持本次搜索顺序） */
        int nidx[MAXMV];
        for (int i = 0; i < sn; i++) nidx[i] = i;
        for (int i = 1; i < sn; i++) {
            int k = nidx[i], j = i - 1;
            while (j >= 0 && sc_scores[nidx[j]] < sc_scores[k]) {
                nidx[j + 1] = nidx[j];
                j--;
            }
            nidx[j + 1] = k;
        }
        for (int i = 0; i < sn; i++) ordered[i] = sc_moves[nidx[i]];
        if (g_deadline_set) {
            double now1 = now_s();
            if (now1 > g_deadline) break;
            if (d >= 3 && d < depth_cap &&
                (now1 - t_start) + (now1 - iter_t0) *
                    (g_tmfix ? TM_COEF : 2.0) > main_budget)
                break;
        }
    }
    if (time_limit > 0)
        g_main_end_frac = (now_s() - t_start) / time_limit;
    g_deadline_set = 0;
    if (mate_scan && rs_n > 0) {
        /* Python 语义：主循环的 TimeoutError 被 best_move 捕获后，
         * _root_select 在全新状态下运行（deadline 重置为全量预算，
         * 节点帽仍武装、下个 2048 检查点再触发）。C 侧全局
         * g_aborted 是粘性标志，必须在此清零，否则复核会被上一
         * 阶段的中止误杀（第三十六轮 B 门首跑 42 例失败的根源）。 */
        g_aborted = 0;
        cs_root_select(color, rs_scores, rs_moves, rs_n, h0, big_r, big_b,
                       completed, t_start, time_limit, &bestm, &best);
    }
    *out_move = bestm;
    *out_score = best;
    *out_nodes = g_nodes;
    *out_completed = completed;
    *out_tt_count = tt_count;
    *out_scan_ran = g_rs.ran;
    if (g_rs.ran) {
        *out_scan_worst = g_rs.mate_scan_worst;
        *out_tie = g_rs.tie_group;
        *out_rechecked = g_rs.rechecked;
        *out_deepened = g_rs.deepened;
        *out_recheck_aborted = g_rs.aborted;
        *out_band = g_rs.band;
    } else {
        *out_scan_worst = -1;
        *out_tie = *out_rechecked = *out_deepened = 0;
        *out_recheck_aborted = *out_band = 0;
    }
    return 1;
}
