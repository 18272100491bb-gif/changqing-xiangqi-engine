#!/usr/bin/env python3
"""从组合版 csearch.c 生成根层回放插桩拷贝（只加影子记录 + 诊断入口）。

照 root-audit/make_instr.py 的路子，适配 rootfix 之后的代码：每处替换
都断言命中次数，源文件变了就硬失败，不静默凑合。引擎本体一字不改，
影子代码只往 au_* 全局量里抄现成的值，不参与任何判断；诊断入口
（cs_diag_*）只在回放脚本显式调用时跑，best_move 路径碰不到。

用法: make_instr.py <repo_dir> <out_c>

cs_audit_json() 返回（着法都是 frm*90+to 的整数，Python 侧转 UCI）:
{"n_legal":n, "pv":m, "pv_score":s, "select_ran":0/1, "pick":m,
 "rs":[[move,alpha_before,val_pre_penalty,penalty,score,exact_flag],...],
   # 被采纳迭代的根分数表，搜索顺序；半截迭代就只有搜完的那几手
 "rs_depth":d, "ord_adopted":[m,...],   # 采纳迭代的完整搜索顺序（含没搜到的）
 "complete":[[...同 rs...],...], "complete_depth":d,
   # 最后一个整层搜完的迭代（采纳半截时拿来对照丢了什么）
 "iters":[[d,sn,n_legal,bestm,best,aborted,nodes_end],...],
 "nc":n,"np":n,"ng":n,"nb":n,"ne":n,"nt":n,
 "cands":[[move,init,threat,pool,group,band,eligible,tied,final,
            exact_flag_init,exact_flag_final,has_exact,exact],...],
 "attempted":0/1,"first_ok":0/1,"aborted":0/1,
 "rechecked_raw":n,"deepened_raw":n,"deep_attempted":0/1,
 "deep_aborted":0/1,"deep_applied":0/1,"source":n,
 "nodes_main":n,"nodes_first":n}
"""
import os
import sys

repo, out = sys.argv[1], sys.argv[2]
src = open(os.path.join(repo, 'csearch.c'), encoding='utf-8').read()


def rep(old, new, n=1):
    global src
    c = src.count(old)
    assert c == n, f'pattern hits {c} != {n}: {old[:100]!r}'
    src = src.replace(old, new)


rep('#include <time.h>', '#include <time.h>\n#include <stdio.h>')

GLOBALS = r'''
/* ===== 根层回放影子记录（临时拷贝，不改语义） ===== */
static int au_n_legal = 0;
static int au_rs_n = 0, au_rs_depth = 0;
static int au_rs_move[MAXMV], au_rs_alpha[MAXMV], au_rs_pre[MAXMV],
           au_rs_pen[MAXMV], au_rs_score[MAXMV], au_rs_exact[MAXMV];
static int au_ord_n = 0, au_ord[MAXMV];
static int au_cp_n = 0, au_cp_depth = 0;
static int au_cp_move[MAXMV], au_cp_alpha[MAXMV], au_cp_pre[MAXMV],
           au_cp_pen[MAXMV], au_cp_score[MAXMV], au_cp_exact[MAXMV];
static int au_it_n = 0;
static int au_it_d[128], au_it_sn[128], au_it_bestm[128], au_it_best[128],
           au_it_ab[128];
static long long au_it_nodes[128];
static int au_pv_move = -1, au_pv_score = 0, au_select_ran = 0;
static int au_nc = 0, au_np = 0, au_ng = 0, au_nb = 0, au_ne = 0, au_nt = -1;
static int au_c_move[8], au_c_init[8], au_c_threat[8], au_c_pool[8],
           au_c_group[8], au_c_band[8], au_c_elig[8], au_c_tied[8],
           au_c_final[8], au_c_ex0[8], au_c_ex1[8], au_c_hasex[8],
           au_c_ex[8];
static int au_attempted = 0, au_first_ok = 0, au_aborted = 0,
           au_rechecked_raw = 0, au_deepened_raw = 0,
           au_deep_attempted = 0, au_deep_aborted = 0, au_deep_applied = 0,
           au_source = -1, au_pick = -1;
static long long au_nodes_main = 0, au_nodes_first = 0;
static int au_mv_pre = 0, au_mv_pen = 0;  /* 最近一次 root_move_value */

static int au_dump_rs(char *buf, int o, int cap, int n, const int *mv,
                      const int *al, const int *pre, const int *pen,
                      const int *sc, const int *ex) {
    for (int i = 0; i < n; i++)
        o += snprintf(buf + o, cap - o, "%s[%d,%d,%d,%d,%d,%d]",
                      i ? "," : "", mv[i], al[i], pre[i], pen[i], sc[i],
                      ex[i]);
    return o;
}

const char *cs_audit_json(void) {
    static char buf[262144];
    int o = 0, cap = (int)sizeof(buf);
    o += snprintf(buf + o, cap - o,
        "{\"n_legal\":%d,\"pv\":%d,\"pv_score\":%d,\"select_ran\":%d,"
        "\"pick\":%d,\"rs_depth\":%d,\"rs\":[",
        au_n_legal, au_pv_move, au_pv_score, au_select_ran, au_pick,
        au_rs_depth);
    o = au_dump_rs(buf, o, cap, au_rs_n, au_rs_move, au_rs_alpha, au_rs_pre,
                   au_rs_pen, au_rs_score, au_rs_exact);
    o += snprintf(buf + o, cap - o, "],\"ord_adopted\":[");
    for (int i = 0; i < au_ord_n; i++)
        o += snprintf(buf + o, cap - o, "%s%d", i ? "," : "", au_ord[i]);
    o += snprintf(buf + o, cap - o,
                  "],\"complete_depth\":%d,\"complete\":[", au_cp_depth);
    o = au_dump_rs(buf, o, cap, au_cp_n, au_cp_move, au_cp_alpha, au_cp_pre,
                   au_cp_pen, au_cp_score, au_cp_exact);
    o += snprintf(buf + o, cap - o, "],\"iters\":[");
    for (int i = 0; i < au_it_n; i++)
        o += snprintf(buf + o, cap - o, "%s[%d,%d,%d,%d,%d,%lld]",
                      i ? "," : "", au_it_d[i], au_it_sn[i], au_it_bestm[i],
                      au_it_best[i], au_it_ab[i], au_it_nodes[i]);
    o += snprintf(buf + o, cap - o,
        "],\"nc\":%d,\"np\":%d,\"ng\":%d,\"nb\":%d,\"ne\":%d,\"nt\":%d,"
        "\"cands\":[", au_nc, au_np, au_ng, au_nb, au_ne, au_nt);
    for (int i = 0; i < au_nc; i++)
        o += snprintf(buf + o, cap - o,
            "%s[%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d]", i ? "," : "",
            au_c_move[i], au_c_init[i], au_c_threat[i], au_c_pool[i],
            au_c_group[i], au_c_band[i], au_c_elig[i], au_c_tied[i],
            au_c_final[i], au_c_ex0[i], au_c_ex1[i], au_c_hasex[i],
            au_c_ex[i]);
    o += snprintf(buf + o, cap - o,
        "],\"attempted\":%d,\"first_ok\":%d,\"aborted\":%d,"
        "\"rechecked_raw\":%d,\"deepened_raw\":%d,\"deep_attempted\":%d,"
        "\"deep_aborted\":%d,\"deep_applied\":%d,\"source\":%d,"
        "\"nodes_main\":%lld,\"nodes_first\":%lld}",
        au_attempted, au_first_ok, au_aborted, au_rechecked_raw,
        au_deepened_raw, au_deep_attempted, au_deep_aborted,
        au_deep_applied, au_source, au_nodes_main, au_nodes_first);
    return buf;
}

'''
rep('/* ---------------- 根选着层 ---------------- */',
    GLOBALS + '/* ---------------- 根选着层 ---------------- */')

# ---- cs_root_move_value：记罚分前的值和罚分（探针要分开读） ----
rep("""    int val = -cs_search(opp, depth - 1, -INF, INF, 1, nh, nbr, nbb);
    if (!g_aborted && seen_n > 0 && val > -64) {
        char fen[100];
        bd_fen(opp, fen);
        if (seen_has(fen)) val -= 515;
    }""",
"""    int val = -cs_search(opp, depth - 1, -INF, INF, 1, nh, nbr, nbb);
    au_mv_pre = val; au_mv_pen = 0;
    if (!g_aborted && seen_n > 0 && val > -64) {
        char fen[100];
        bd_fen(opp, fen);
        if (seen_has(fen)) { val -= 515; au_mv_pen = 515; }
    }""")

# ---- cs_root_select ----
rep("""    g_rs.nodes_main = g_nodes;
    g_rs.nodes_first = g_nodes;""",
"""    g_rs.nodes_main = g_nodes;
    g_rs.nodes_first = g_nodes;
    au_nc = au_np = au_ng = au_nb = au_ne = 0; au_nt = -1;
    au_attempted = au_first_ok = au_aborted = 0;
    au_rechecked_raw = au_deepened_raw = 0;
    au_deep_attempted = au_deep_aborted = au_deep_applied = 0;
    au_source = -1; au_pick = -1;
    for (int i = 0; i < 8; i++)
        au_c_pool[i] = au_c_group[i] = au_c_band[i] = au_c_elig[i] =
            au_c_tied[i] = au_c_hasex[i] = 0;""")

rep("""    int pool[8], np = 0;""",
"""    au_nc = nc;
    for (int i = 0; i < nc; i++) {
        au_c_move[i] = info[i].move; au_c_init[i] = info[i].score;
        au_c_threat[i] = info[i].threat; au_c_final[i] = info[i].score;
        au_c_ex0[i] = info[i].exact_flag; au_c_ex1[i] = info[i].exact_flag;
        au_c_ex[i] = 0;
    }
    int pool[8], np = 0;""")

rep("""    int attempted = 0, first_ok = 0;""",
"""    au_np = np; au_ng = ng;
    for (int i = 0; i < np; i++) au_c_pool[pool[i]] = 1;
    for (int i = 0; i < ng; i++) au_c_group[group[i]] = 1;
    int attempted = 0, first_ok = 0;""")

rep("""            if (nt > 1 && nt <= 4) {""",
"""            au_nt = nt;
            for (int i = 0; i < nt; i++) au_c_tied[tied[i]] = 1;
            if (nt > 1 && nt <= 4) {""")

# 复核/加深原始计数：rootfix 中止路径会把 rechecked 清零，先抄一份
rep("""            } else {
                aborted = 1;
                rechecked = deepened = 0;
            }
        } else if (ok) {""",
"""            } else {
                aborted = 1;
                au_rechecked_raw = rechecked; au_deepened_raw = deepened;
                rechecked = deepened = 0;
            }
        } else if (ok) {""")

rep("""        } else {
            aborted = 1;
            rechecked = deepened = 0;
        }
    }
    int eligible[8], ne = 0, source = 0;""",
"""        } else {
            aborted = 1;
            au_rechecked_raw = rechecked; au_deepened_raw = deepened;
            rechecked = deepened = 0;
        }
    }
    au_attempted = attempted; au_first_ok = first_ok; au_aborted = aborted;
    au_deep_attempted = deep_attempted; au_deep_aborted = deep_aborted;
    au_deep_applied = deep_applied;
    if (!aborted) {
        au_rechecked_raw = rechecked; au_deepened_raw = deepened;
    }
    int eligible[8], ne = 0, source = 0;""")

FINAL = """    au_ne = ne;
    for (int i = 0; i < ne; i++) au_c_elig[eligible[i]] = 1;
    for (int i = 0; i < nc; i++) {
        au_c_final[i] = info[i].score; au_c_ex1[i] = info[i].exact_flag;
        au_c_hasex[i] = info[i].has_exact; au_c_ex[i] = info[i].exact;
    }
    au_nodes_main = g_rs.nodes_main; au_nodes_first = g_rs.nodes_first;
"""

# 无精确候选回 PV 的提前返回
rep("""        g_rs.pv_move = pv_move;
        g_rs.pv_score = pv_score;
        *out_move = pv_move;""",
FINAL + """    au_nb = 0; au_source = 4; au_pick = pv_move;
        g_rs.pv_move = pv_move;
        g_rs.pv_score = pv_score;
        *out_move = pv_move;""")

rep("""    g_rs.pv_move = pv_move;
    g_rs.pv_score = pv_score;
    *out_move = info[pick].move;""",
FINAL + """    au_nb = nb; au_source = source; au_pick = info[pick].move;
    for (int i = 0; i < nb; i++) au_c_band[band[i]] = 1;
    g_rs.pv_move = pv_move;
    g_rs.pv_score = pv_score;
    *out_move = info[pick].move;""")

# ---- 诊断入口（回放脚本显式调用，best_move 路径碰不到） ----
DIAG = r'''
/* ===== 根层回放诊断入口（临时拷贝独有） =====
 * cs_diag_move_value：冷启动（cs_reset 清 TT/杀手/历史）全窗定深搜
 * 一手根着法，语义就是引擎自己复核用的 cs_root_move_value（含 seen
 * 罚分，seen 由调用方事先 cs_seen_clear/add 摆好，这里不清）。
 * max_nodes>0 是安全帽，撞帽返回 1 且 out_val 无效——定深全窗在个别
 * 局面会爆，批量跑必须有帽，撞帽要显式报不许拿半截分凑。
 * 注意它跟引擎复核的差别只有 TT 温度：复核吃主搜索留下的热 TT，
 * 这里每手都冷启动，所以不同着法之间可比、跟采纳迭代的分不可
 * 逐分对账（TT/LMR 让全窗值本身也不是精确 minimax）。 */
int cs_diag_move_value(const signed char *board, int color, int move,
                       int depth, long long max_nodes, int *out_val,
                       long long *out_nodes, int *out_pre, int *out_pen) {
    cs_reset();
    bd_set(board);
    if (g_nnue && g_nnue_inc) nn_inc_refresh_root(B);
    g_max_nodes = max_nodes;
    g_deadline_set = 0;
    g_aborted = 0;
    uint64_t h0 = bd_zobrist(color);
    int big_r = 0, big_b = 0;
    for (int i = 0; i < 90; i++) {
        signed char p = B[i];
        if (p != EMPTY && ISBIGT(TYPEOF(p))) {
            if (p < 7) big_r++; else big_b++;
        }
    }
    int v = 0;
    int ab = cs_root_move_value(color, move, depth, h0, big_r, big_b, &v);
    *out_val = v;
    *out_nodes = g_nodes;
    *out_pre = au_mv_pre;
    *out_pen = au_mv_pen;
    g_max_nodes = 0;
    return ab;
}

/* 任意一手合法着的杀棋威胁等级（引擎只给前 8 名算，诊断常要问
 * 皮卡鱼正招的）。会动常驻棋盘，调用方在回放之后、下一手搜索
 * 之前用，best_move 入口本来就全量重摆。 */
int cs_diag_threat(const signed char *board, int color, int move) {
    bd_set(board);
    bd_make(move);
    int t = cs_mate_threat(color);
    bd_unmake();
    return t;
}

/* 搜索结束后沿 TT 走一条线。引擎本身不存 PV 线（根局面不进 TT），
 * 这条线是事后拼的：半截迭代和复核尝试都往 TT 里写过东西，深处
 * 可能拼到旧迭代甚至别的分支的着法。只能当「引擎大概在想什么」
 * 看，不许当判别证据。逐步验合法，断了就停。 */
int cs_diag_tt_pv(const signed char *board, int color, int first,
                  int *out_moves, int *out_depths, int *out_flags, int max) {
    bd_set(board);
    int mv = first, k = 0;
    static int legal[MAXMV], ps[MAXMV];
    while (k < max && mv >= 0) {
        int n = gen_legal(color, bd_in_check(color), 0, legal, ps);
        int ok = 0;
        for (int i = 0; i < n; i++) if (legal[i] == mv) ok = 1;
        if (!ok) break;
        out_moves[k] = mv;
        if (k == 0) { out_depths[k] = -1; out_flags[k] = -1; }
        k++;
        bd_make(mv);
        color ^= 1;
        uint64_t h = bd_zobrist(color);
        int ed, ev, ef, em;
        if (!tt_probe(h, &ed, &ev, &ef, &em)) break;
        mv = em;
        if (k < max) { out_depths[k] = ed; out_flags[k] = ef; }
    }
    return k;
}

'''
rep('/* best_move 的搜索部分', DIAG + '/* best_move 的搜索部分')

# ---- cs_root ----
rep("""    g_rs.ran = 0;
    int moves[MAXMV];""",
"""    g_rs.ran = 0;
    au_rs_n = au_cp_n = au_ord_n = au_it_n = 0;
    au_rs_depth = au_cp_depth = 0;
    au_pv_move = -1; au_pv_score = 0; au_select_ran = 0; au_pick = -1;
    au_nc = au_np = au_ng = au_nb = au_ne = 0; au_nt = -1;
    au_attempted = au_first_ok = au_aborted = 0;
    au_rechecked_raw = au_deepened_raw = 0;
    au_deep_attempted = au_deep_aborted = au_deep_applied = 0;
    au_source = -1; au_nodes_main = au_nodes_first = 0;
    int moves[MAXMV];""")

rep("""    int n = gen_legal(color, bd_in_check(color), 0, moves, pseudo_buf[MAXPLY]);""",
"""    int n = gen_legal(color, bd_in_check(color), 0, moves, pseudo_buf[MAXPLY]);
    au_n_legal = n;""")

rep("""        int sc_scores[MAXMV], sc_moves[MAXMV], sc_exact[MAXMV], sn = 0;""",
"""        int sc_scores[MAXMV], sc_moves[MAXMV], sc_exact[MAXMV], sn = 0;
        int sc_alpha[MAXMV], sc_pre[MAXMV], sc_pen[MAXMV];
        int au_ord_it[MAXMV];
        for (int i = 0; i < n; i++) au_ord_it[i] = ordered[i];""")

rep("""            int is_exact = val > alpha_before;
            if (!g_aborted && seen_n > 0 && val > -64) {
                char fen[100];
                bd_fen(opp, fen);
                if (seen_has(fen)) val -= 515;
            }""",
"""            int is_exact = val > alpha_before;
            int au_pre = val, au_pen = 0;
            if (!g_aborted && seen_n > 0 && val > -64) {
                char fen[100];
                bd_fen(opp, fen);
                if (seen_has(fen)) { val -= 515; au_pen = 515; }
            }""")

rep("""            sc_scores[sn] = val;
            sc_moves[sn] = move;
            sc_exact[sn] = is_exact;""",
"""            sc_scores[sn] = val;
            sc_moves[sn] = move;
            sc_exact[sn] = is_exact;
            sc_alpha[sn] = alpha_before; sc_pre[sn] = au_pre;
            sc_pen[sn] = au_pen;""")

# 每层迭代的摘要（中止和搜完都记）
rep("""        if (iter_aborted) {""",
"""        if (au_it_n < 128) {
            int q = au_it_n++;
            au_it_d[q] = d; au_it_sn[q] = sn; au_it_bestm[q] = cur_m;
            au_it_best[q] = cur_best; au_it_ab[q] = iter_aborted;
            au_it_nodes[q] = g_nodes;
        }
        if (iter_aborted) {""")

SNAP_RS = """                au_rs_n = sn; au_rs_depth = d; au_ord_n = n;
                for (int i = 0; i < n; i++) au_ord[i] = au_ord_it[i];
                for (int i = 0; i < sn; i++) {
                    au_rs_move[i] = sc_moves[i]; au_rs_alpha[i] = sc_alpha[i];
                    au_rs_pre[i] = sc_pre[i]; au_rs_pen[i] = sc_pen[i];
                    au_rs_score[i] = sc_scores[i];
                    au_rs_exact[i] = sc_exact[i];
                }
"""
rep("""                g_salvaged = 1;""", SNAP_RS + """                g_salvaged = 1;""")

rep("""        /* ordered 按 -score 稳定重排（同分保持本次搜索顺序） */""",
"""        au_rs_n = sn; au_rs_depth = d; au_ord_n = n;
        au_cp_n = sn; au_cp_depth = d;
        for (int i = 0; i < n; i++) au_ord[i] = au_ord_it[i];
        for (int i = 0; i < sn; i++) {
            au_rs_move[i] = sc_moves[i]; au_rs_alpha[i] = sc_alpha[i];
            au_rs_pre[i] = sc_pre[i]; au_rs_pen[i] = sc_pen[i];
            au_rs_score[i] = sc_scores[i]; au_rs_exact[i] = sc_exact[i];
            au_cp_move[i] = sc_moves[i]; au_cp_alpha[i] = sc_alpha[i];
            au_cp_pre[i] = sc_pre[i]; au_cp_pen[i] = sc_pen[i];
            au_cp_score[i] = sc_scores[i]; au_cp_exact[i] = sc_exact[i];
        }
        /* ordered 按 -score 稳定重排（同分保持本次搜索顺序） */""")

rep("""    if (mate_scan && rs_n > 0) {""",
"""    au_pv_move = bestm; au_pv_score = best;
    if (mate_scan && rs_n > 0) {
        au_select_ran = 1;""")

os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
open(out, 'w', encoding='utf-8').write(src)
print('wrote', out, len(src), file=sys.stderr)
