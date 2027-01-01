/* 第三十六轮线 2：C 内部随机对局 fuzz（百万级局面）。
 * 自包含可执行文件（#include cboard.c），xorshift64* 固定种子。
 * 每步校验：
 *  1) 增量 Zobrist（走子方异或 SIDE + 子力进出）== bd_zobrist 全量
 *     重算（对手回合口径）；
 *  2) make 后 unmake，棋盘逐格 == 走子前快照；再重新 make 继续；
 *  3) captures-only 生成集 ⊆ 全量生成集，且恰为其中吃子着的集合；
 *  4) bd_has_legal(color, checked) == (bd_gen2 全量计数 > 0)，
 *     checked 取真实将军状态与强制 1 两种；
 *  5) 落子后对方王格 attacked 状态 == bd_in_check(对方)。
 * 计数经 stdout 输出 JSON 一行；任一校验失败 err 计数并记录首例。
 * 用法: fuzz36 <seed> <games> <max_ply>
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifndef MAXMV
#define MAXMV 512
#endif
#include "cboard.c"

static uint64_t rs;
static uint64_t rnd(void) {
    rs ^= rs >> 12;
    rs ^= rs << 25;
    rs ^= rs >> 27;
    return rs * 0x2545F4914F6CDD1DULL;
}

/* 初始局面编码由 fuzz36.py 从 engine_v516r.START_FEN 生成
 * startpos36.bin（90 字节）后以 argv[4] 传入，避免手写行序出错；
 * 无参数时用内置数组（与 Python 编码经 fuzz36.py 断言一致才用）。 */
static const signed char START_ENC[90] = {
    7, 8, 9, 10, 11, 10, 9, 8, 7,
    -1, -1, -1, -1, -1, -1, -1, -1, -1,
    -1, 12, -1, -1, -1, -1, -1, 12, -1,
    13, -1, 13, -1, 13, -1, 13, -1, 13,
    -1, -1, -1, -1, -1, -1, -1, -1, -1,
    -1, -1, -1, -1, -1, -1, -1, -1, -1,
    6, -1, 6, -1, 6, -1, 6, -1, 6,
    -1, 5, -1, -1, -1, -1, -1, 5, -1,
    -1, -1, -1, -1, -1, -1, -1, -1, -1,
    0, 1, 2, 3, 4, 3, 2, 1, 0
};

int main(int argc, char **argv) {
    uint64_t seed = argc > 1 ? strtoull(argv[1], 0, 10) : 20261216ULL;
    int games = argc > 2 ? atoi(argv[2]) : 20000;
    int max_ply = argc > 3 ? atoi(argv[3]) : 160;
    rs = seed ? seed : 1;
    signed char start_enc[90];
    memcpy(start_enc, START_ENC, 90);
    if (argc > 4) {
        FILE *f = fopen(argv[4], "rb");
        if (!f || fread(start_enc, 1, 90, f) != 90) {
            fprintf(stderr, "cannot read startpos file\n");
            return 2;
        }
        fclose(f);
    }
    long positions = 0, err_zob = 0, err_undo = 0, err_cap = 0,
         err_hl = 0, err_chk = 0;
    int mv[MAXMV], caps[MAXMV];
    signed char snap[90];
    for (int g = 0; g < games; g++) {
        bd_set(start_enc);
        uint64_t h = bd_zobrist(0);
        int color = 0;
        for (int ply = 0; ply < max_ply; ply++) {
            int checked = bd_in_check(color);
            int n = bd_gen2(color, 0, mv);
            int nc = bd_gen2(color, 1, caps);
            /* 校验 3：captures-only 恰为全量中的吃子着 */
            int ncap_full = 0;
            for (int i = 0; i < n; i++)
                if (B[mv[i] % 90] != EMPTY) ncap_full++;
            if (nc != ncap_full) {
                err_cap++;
            } else {
                for (int i = 0; i < nc; i++) {
                    int found = 0;
                    for (int j = 0; j < n; j++)
                        if (caps[i] == mv[j]) { found = 1; break; }
                    if (!found || B[caps[i] % 90] == EMPTY) {
                        err_cap++;
                        break;
                    }
                }
            }
            /* 校验 4：has_legal 两种 checked 口径 */
            if (bd_has_legal(color, checked) != (n > 0)) err_hl++;
            if (bd_has_legal(color, 1) != (n > 0)) err_hl++;
            positions++;
            if (n == 0) break;
            int move = mv[rnd() % (uint64_t)n];
            int frm = move / 90, to = move % 90;
            signed char piece = B[frm], cap = B[to];
            memcpy(snap, B, 90);
            bd_make(move);
            /* 校验 5：对方将军状态与王格 attacked 一致 */
            int oking = king_sq(color ^ 1);
            if (oking >= 0 &&
                bd_in_check(color ^ 1) != attacked(B, oking, color))
                err_chk++;
            /* 校验 1：增量 zobrist == 重算 */
            uint64_t h2 = h ^ ZOB_SIDE ^ ZOB[piece][frm] ^ ZOB[piece][to];
            if (cap != EMPTY) h2 ^= ZOB[cap][to];
            if (bd_zobrist(color ^ 1) != h2) err_zob++;
            /* 校验 2：unmake 还原 */
            bd_unmake();
            if (memcmp(B, snap, 90) != 0) err_undo++;
            bd_make(move);
            h = h2;
            color ^= 1;
        }
    }
    printf("{\"positions\": %ld, \"err_zobrist\": %ld, \"err_undo\": %ld, "
           "\"err_captures\": %ld, \"err_has_legal\": %ld, "
           "\"err_check\": %ld}\n",
           positions, err_zob, err_undo, err_cap, err_hl, err_chk);
    return (err_zob || err_undo || err_cap || err_hl || err_chk) ? 1 : 0;
}
