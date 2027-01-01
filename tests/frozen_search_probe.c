/* Diagnostic-only translation unit. Includes the public pinned search source
 * to exercise internal qsearch/TT paths without changing the engine. */
#include "csearch.c"

static void prepare(const signed char *board) {
    cs_reset();
    bd_set(board);
    if (g_nnue && g_nnue_inc) nn_inc_refresh_root(B);
    g_max_nodes = 0;
    g_deadline_set = 0;
}

long long probe_perft(const signed char *board, int turn, int depth) {
    prepare(board);
    return bd_perft(turn, depth);
}

void probe_terminal(const signed char *board, int turn, int *out) {
    prepare(board);
    out[0] = bd_in_check(turn);
    out[1] = bd_has_legal(turn, out[0]);
    out[2] = cs_qsearch(turn, -INF, INF, 3, out[0], 1, 0, 1);
}

void probe_tt(const signed char *board, int turn, int *out) {
    prepare(board);
    int red = 0, black = 0;
    for (int sq = 0; sq < 90; sq++) {
        if (B[sq] != EMPTY && ISBIGT(TYPEOF(B[sq]))) {
            if (B[sq] < 7) red++;
            else black++;
        }
    }
    const uint64_t key = bd_zobrist(turn);
    out[0] = cs_search(turn, 2, -INF, INF, 1, key, red, black, 0);
    int depth, value, flag, move;
    out[1] = tt_probe(key, &depth, &value, &flag, &move);
    out[2] = out[1] ? depth : -1;
    out[3] = cs_search(turn, 2, -INF, INF, 3, key, red, black, 0);
    prepare(board);
    out[4] = cs_search(turn, 2, -INF, INF, 3, key, red, black, 0);
}
