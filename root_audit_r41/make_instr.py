#!/usr/bin/env python3
"""从仓库现行 csearch.c 生成根层审计插桩拷贝（只加影子记录）。

用法: make_instr.py <repo_dir> <out_c>
每处替换都断言命中次数，源文件变了就硬失败，不静默凑合。
记录内容见 root-audit-prereg-r41.md 第三节。cs_audit_json() 返回:
{"pv":move,"pv_score":s,"select_ran":0/1,
 "rs":[[move,alpha_before,val_pre,penalty,score],...],   # 采纳迭代序
 "nc":n,"np":n,"ng":n,"nb":n,"nt":n,
 "cands":[[move,init,threat,pool,group,band,final,has_exact_raw,exact_raw],...],
 "attempted":0/1,"aborted":0/1,"abort_stage":0/1/2,
 "rechecked_raw":n,"deepened_raw":n,"pick":move}
"""
import sys, os

repo, out = sys.argv[1], sys.argv[2]
src = open(os.path.join(repo, 'csearch.c')).read()

def rep(old, new, n=1):
    global src
    c = src.count(old)
    assert c == n, f'pattern hits {c} != {n}: {old[:80]!r}'
    src = src.replace(old, new)

rep('#include <time.h>', '#include <time.h>\n#include <stdio.h>')

GLOBALS = r'''
/* ===== 第41轮根层审计影子记录（临时拷贝，不改语义） ===== */
static int au_rs_n = 0;
static int au_rs_move[MAXMV], au_rs_alpha[MAXMV], au_rs_pre[MAXMV],
           au_rs_pen[MAXMV], au_rs_score[MAXMV];
static int au_pv_move = -1, au_pv_score = 0, au_select_ran = 0;
static int au_nc = 0, au_np = 0, au_ng = 0, au_nb = 0, au_nt = -1;
static int au_c_move[8], au_c_init[8], au_c_threat[8], au_c_pool[8],
           au_c_group[8], au_c_band[8], au_c_final[8], au_c_hasex[8],
           au_c_ex[8];
static int au_attempted = 0, au_aborted = 0, au_abort_stage = 0,
           au_rechecked_raw = 0, au_deepened_raw = 0, au_pick = -1;

const char *cs_audit_json(void) {
    static char buf[131072];
    int o = 0;
    o += snprintf(buf + o, sizeof(buf) - o,
        "{\"pv\":%d,\"pv_score\":%d,\"select_ran\":%d,\"rs\":[",
        au_pv_move, au_pv_score, au_select_ran);
    for (int i = 0; i < au_rs_n; i++)
        o += snprintf(buf + o, sizeof(buf) - o, "%s[%d,%d,%d,%d,%d]",
            i ? "," : "", au_rs_move[i], au_rs_alpha[i], au_rs_pre[i],
            au_rs_pen[i], au_rs_score[i]);
    o += snprintf(buf + o, sizeof(buf) - o,
        "],\"nc\":%d,\"np\":%d,\"ng\":%d,\"nb\":%d,\"nt\":%d,\"cands\":[",
        au_nc, au_np, au_ng, au_nb, au_nt);
    for (int i = 0; i < au_nc; i++)
        o += snprintf(buf + o, sizeof(buf) - o,
            "%s[%d,%d,%d,%d,%d,%d,%d,%d,%d]", i ? "," : "",
            au_c_move[i], au_c_init[i], au_c_threat[i], au_c_pool[i],
            au_c_group[i], au_c_band[i], au_c_final[i], au_c_hasex[i],
            au_c_ex[i]);
    o += snprintf(buf + o, sizeof(buf) - o,
        "],\"attempted\":%d,\"aborted\":%d,\"abort_stage\":%d,"
        "\"rechecked_raw\":%d,\"deepened_raw\":%d,\"pick\":%d}",
        au_attempted, au_aborted, au_abort_stage, au_rechecked_raw,
        au_deepened_raw, au_pick);
    return buf;
}

'''
rep('/* ---------------- 根选着层 ---------------- */',
    GLOBALS + '/* ---------------- 根选着层 ---------------- */')

# ---- cs_root_select ----
rep("""    /* cands = sorted(_root_scores, key=-score)[:8]，稳定排序 */""",
"""    au_nc = au_np = au_ng = au_nb = 0; au_nt = -1;
    au_attempted = au_aborted = au_abort_stage = 0;
    au_rechecked_raw = au_deepened_raw = 0; au_pick = -1;
    for (int i = 0; i < 8; i++)
        au_c_pool[i] = au_c_group[i] = au_c_band[i] = au_c_hasex[i] = 0;
    /* cands = sorted(_root_scores, key=-score)[:8]，稳定排序 */""")

rep("""    int pool[8], np = 0;""",
"""    au_nc = nc;
    for (int i = 0; i < nc; i++) {
        au_c_move[i] = info[i].move; au_c_init[i] = info[i].score;
        au_c_threat[i] = info[i].threat; au_c_final[i] = info[i].score;
        au_c_ex[i] = 0;
    }
    int pool[8], np = 0;""")

rep("""    int rechecked = 0, deepened = 0, aborted = 0;
    if (ng > 1 && completed >= 2) {""",
"""    au_np = np; au_ng = ng;
    for (int i = 0; i < np; i++) au_c_pool[pool[i]] = 1;
    for (int i = 0; i < ng; i++) au_c_group[group[i]] = 1;
    int rechecked = 0, deepened = 0, aborted = 0;
    if (ng > 1 && completed >= 2) {
        au_attempted = 1;""")

rep("""            if (cs_root_move_value(color, info[group[gi]].move, completed,
                                   h0, big_r, big_b, &v)) {
                ok = 0;""",
"""            if (cs_root_move_value(color, info[group[gi]].move, completed,
                                   h0, big_r, big_b, &v)) {
                ok = 0; au_abort_stage = 1;""")

rep("""            if (nt > 1 && nt <= 4) {""",
"""            au_nt = nt;
            if (nt > 1 && nt <= 4) {""")

rep("""                                           completed + 1, h0, big_r, big_b,
                                           &v)) {
                        ok = 0;""",
"""                                           completed + 1, h0, big_r, big_b,
                                           &v)) {
                        ok = 0; au_abort_stage = 2;""")

rep("""            aborted = 1;
            rechecked = deepened = 0;""",
"""            aborted = 1;
            au_rechecked_raw = rechecked; au_deepened_raw = deepened;
            rechecked = deepened = 0;""")

rep("""    g_rs.ran = 1;""",
"""    au_nb = nb; au_aborted = aborted; au_pick = info[pick].move;
    if (!aborted) {
        au_rechecked_raw = rechecked; au_deepened_raw = deepened;
    }
    for (int i = 0; i < nb; i++) au_c_band[band[i]] = 1;
    for (int i = 0; i < nc; i++) {
        au_c_final[i] = info[i].score;
        au_c_hasex[i] = info[i].has_exact; au_c_ex[i] = info[i].exact;
    }
    g_rs.ran = 1;""")

# ---- cs_root ----
rep("""    g_max_nodes = max_nodes;
    g_rs.ran = 0;""",
"""    g_max_nodes = max_nodes;
    g_rs.ran = 0;
    au_rs_n = 0; au_pv_move = -1; au_pv_score = 0; au_select_ran = 0;
    au_nc = au_np = au_ng = au_nb = 0; au_nt = -1; au_pick = -1;
    au_attempted = au_aborted = au_abort_stage = 0;
    au_rechecked_raw = au_deepened_raw = 0;""")

rep("""        int sc_scores[MAXMV], sc_moves[MAXMV], sn = 0;""",
"""        int sc_scores[MAXMV], sc_moves[MAXMV], sn = 0;
        int sc_alpha[MAXMV], sc_pre[MAXMV], sc_pen[MAXMV];""")

rep("""            int val = -cs_search(opp, d - 1, -INF, -alpha, 1, nh, nbr, nbb);""",
"""            int au_ab = alpha;
            int val = -cs_search(opp, d - 1, -INF, -alpha, 1, nh, nbr, nbb);
            int au_pre = val, au_pen = 0;""")

rep("""                if (seen_has(fen)) val -= 515;""",
"""                if (seen_has(fen)) { val -= 515; au_pen = 515; }""")

rep("""            sc_scores[sn] = val;
            sc_moves[sn] = move;""",
"""            sc_scores[sn] = val;
            sc_moves[sn] = move;
            sc_alpha[sn] = au_ab; sc_pre[sn] = au_pre; sc_pen[sn] = au_pen;""")

rep("""                rs_n = sn;
                for (int i = 0; i < sn; i++) {
                    rs_scores[i] = sc_scores[i];
                    rs_moves[i] = sc_moves[i];
                }""",
"""                rs_n = sn; au_rs_n = sn;
                for (int i = 0; i < sn; i++) {
                    rs_scores[i] = sc_scores[i];
                    rs_moves[i] = sc_moves[i];
                    au_rs_move[i] = sc_moves[i]; au_rs_alpha[i] = sc_alpha[i];
                    au_rs_pre[i] = sc_pre[i]; au_rs_pen[i] = sc_pen[i];
                    au_rs_score[i] = sc_scores[i];
                }""")

rep("""        rs_n = sn;
        for (int i = 0; i < sn; i++) {
            rs_scores[i] = sc_scores[i];
            rs_moves[i] = sc_moves[i];
        }""",
"""        rs_n = sn; au_rs_n = sn;
        for (int i = 0; i < sn; i++) {
            rs_scores[i] = sc_scores[i];
            rs_moves[i] = sc_moves[i];
            au_rs_move[i] = sc_moves[i]; au_rs_alpha[i] = sc_alpha[i];
            au_rs_pre[i] = sc_pre[i]; au_rs_pen[i] = sc_pen[i];
            au_rs_score[i] = sc_scores[i];
        }""")

rep("""    if (mate_scan && rs_n > 0) {""",
"""    au_pv_move = bestm; au_pv_score = best;
    if (mate_scan && rs_n > 0) {
        au_select_ran = 1;""")

open(out, 'w').write(src)
print('wrote', out, len(src))
