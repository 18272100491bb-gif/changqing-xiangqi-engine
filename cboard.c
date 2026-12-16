/* 第三十五轮 C 全量热循环移植 · 第一阶段：棋盘常驻 C 侧 + 着法生成
 * + make/unmake。剂量实测（24s vs 6s 得分率 +10.25 点，过预注册 +5 线）
 * 证明算力即棋力后按拐子授权立项。
 *
 * 语义基准 = engine_v516r 的 pseudo_moves / is_attacked / _legal_filter：
 * - 编码与 eval_c.c 一致：signed char[90]，-1 空，0..6 = R N B A K C P
 *   （红），7..13 = r n b a k c p（黑）；i = y*9 + x，y=0 黑方底线。
 * - 合法着 = 伪合法着（不吃将帅）经落子后自家将帅不被攻击过滤。
 *   Python 版的 FAR_FROM_KING/OFF_LINE 快捷路径只是优化，落子实测与之
 *   等价（7,272 局面着法集合等价门把关）。
 * - is_attacked 不含仕/象攻击（含飞将），与 Python 版一致。
 * 本文件只负责棋盘/着法层；评估由 eval_c.c 的 eval_board 提供，
 * bd_eval() 直接在常驻棋盘上调用它。 */
#include <string.h>

extern int eval_board(const signed char *b);

static signed char B[90];
static signed char undo_cap[1024];
static int undo_move[1024];
static int undo_sp = 0;

#define EMPTY (-1)
#define ISRED(p) ((p) >= 0 && (p) < 7)
#define ISBLACK(p) ((p) >= 7)
#define OWN(p, color) ((color) == 0 ? ISRED(p) : ISBLACK(p))
#define FOE(p, color) ((p) >= 0 && !OWN(p, color))

void bd_set(const signed char *board) {
    memcpy(B, board, 90);
    undo_sp = 0;
}

void bd_get(signed char *out) { memcpy(out, B, 90); }

static int king_sq(int color) {
    signed char k = (color == 0) ? 4 : 11;
    for (int i = 0; i < 90; i++)
        if (B[i] == k) return i;
    return -1;
}

/* sq 是否被 by（0=红 1=黑）攻击；语义同 Python is_attacked。 */
static int attacked(const signed char *b, int sq, int by) {
    int x = sq % 9, y = sq / 9;
    signed char rook = by == 0 ? 0 : 7, king = by == 0 ? 4 : 11,
                cannon = by == 0 ? 5 : 12, horse = by == 0 ? 1 : 8,
                pawn = by == 0 ? 6 : 13;
    static const int DIRS[4][2] = {{1, 0}, {-1, 0}, {0, 1}, {0, -1}};
    for (int d = 0; d < 4; d++) {
        int screens = 0;
        int nx = x, ny = y;
        for (;;) {
            nx += DIRS[d][0]; ny += DIRS[d][1];
            if (nx < 0 || nx > 8 || ny < 0 || ny > 9) break;
            signed char q = b[ny * 9 + nx];
            if (q != EMPTY) {
                if (screens == 0) {
                    if (q == rook || q == king) return 1;
                    screens = 1;
                } else {
                    if (q == cannon) return 1;
                    break;
                }
            }
        }
    }
    /* 马攻击：8 个马位，绊腿格为马位向 sq 方向的正交邻格 */
    static const int KD[8][4] = {
        /* dx, dy（sq 相对马）, leg dx, leg dy（相对马） */
        {1, -2, 0, -1}, {-1, -2, 0, -1}, {1, 2, 0, 1}, {-1, 2, 0, 1},
        {2, -1, 1, 0}, {2, 1, 1, 0}, {-2, -1, -1, 0}, {-2, 1, -1, 0}};
    for (int k = 0; k < 8; k++) {
        int hx = x - KD[k][0], hy = y - KD[k][1];
        if (hx < 0 || hx > 8 || hy < 0 || hy > 9) continue;
        if (b[hy * 9 + hx] == horse &&
            b[(hy + KD[k][3]) * 9 + (hx + KD[k][2])] == EMPTY)
            return 1;
    }
    /* 兵攻击 */
    if (by == 0) {
        if (y + 1 < 10 && b[(y + 1) * 9 + x] == pawn) return 1;
        if (y <= 4) {
            if (x > 0 && b[y * 9 + x - 1] == pawn) return 1;
            if (x < 8 && b[y * 9 + x + 1] == pawn) return 1;
        }
    } else {
        if (y - 1 >= 0 && b[(y - 1) * 9 + x] == pawn) return 1;
        if (y >= 5) {
            if (x > 0 && b[y * 9 + x - 1] == pawn) return 1;
            if (x < 8 && b[y * 9 + x + 1] == pawn) return 1;
        }
    }
    return 0;
}

int bd_in_check(int color) {
    int kp = king_sq(color);
    if (kp < 0) return 0;
    return attacked(B, kp, color ^ 1);
}

/* 伪合法着生成（不含合法性过滤），返回数；moves 编码 from*90+to。 */
static int gen_pseudo(int color, int *mv) {
    int n = 0;
    static const int DIRS[4][2] = {{1, 0}, {-1, 0}, {0, 1}, {0, -1}};
    for (int i = 0; i < 90; i++) {
        signed char p = B[i];
        if (p == EMPTY || !OWN(p, color)) continue;
        int x = i % 9, y = i / 9;
        int t = color == 0 ? p : p - 7;
        if (t == 0) { /* 车 */
            for (int d = 0; d < 4; d++) {
                int nx = x, ny = y;
                for (;;) {
                    nx += DIRS[d][0]; ny += DIRS[d][1];
                    if (nx < 0 || nx > 8 || ny < 0 || ny > 9) break;
                    int to = ny * 9 + nx;
                    if (B[to] == EMPTY) mv[n++] = i * 90 + to;
                    else { if (FOE(B[to], color)) mv[n++] = i * 90 + to; break; }
                }
            }
        } else if (t == 5) { /* 炮 */
            for (int d = 0; d < 4; d++) {
                int screen = 0, nx = x, ny = y;
                for (;;) {
                    nx += DIRS[d][0]; ny += DIRS[d][1];
                    if (nx < 0 || nx > 8 || ny < 0 || ny > 9) break;
                    int to = ny * 9 + nx;
                    if (!screen) {
                        if (B[to] == EMPTY) mv[n++] = i * 90 + to;
                        else screen = 1;
                    } else if (B[to] != EMPTY) {
                        if (FOE(B[to], color)) mv[n++] = i * 90 + to;
                        break;
                    }
                }
            }
        } else if (t == 1) { /* 马 */
            static const int KD[8][4] = {
                {1, -2, 0, -1}, {-1, -2, 0, -1}, {1, 2, 0, 1}, {-1, 2, 0, 1},
                {2, -1, 1, 0}, {2, 1, 1, 0}, {-2, -1, -1, 0}, {-2, 1, -1, 0}};
            for (int k = 0; k < 8; k++) {
                int nx = x + KD[k][0], ny = y + KD[k][1];
                if (nx < 0 || nx > 8 || ny < 0 || ny > 9) continue;
                if (B[(y + KD[k][3]) * 9 + (x + KD[k][2])] != EMPTY) continue;
                int to = ny * 9 + nx;
                if (B[to] == EMPTY || FOE(B[to], color)) mv[n++] = i * 90 + to;
            }
        } else if (t == 2) { /* 象/相 */
            static const int BD[4][2] = {{2, 2}, {2, -2}, {-2, 2}, {-2, -2}};
            for (int k = 0; k < 4; k++) {
                int nx = x + BD[k][0], ny = y + BD[k][1];
                if (nx < 0 || nx > 8 || ny < 0 || ny > 9) continue;
                if (color == 0 ? (ny < 5) : (ny > 4)) continue;
                if (B[(y + BD[k][1] / 2) * 9 + (x + BD[k][0] / 2)] != EMPTY)
                    continue;
                int to = ny * 9 + nx;
                if (B[to] == EMPTY || FOE(B[to], color)) mv[n++] = i * 90 + to;
            }
        } else if (t == 3) { /* 仕/士 */
            static const int AD[4][2] = {{1, 1}, {1, -1}, {-1, 1}, {-1, -1}};
            for (int k = 0; k < 4; k++) {
                int nx = x + AD[k][0], ny = y + AD[k][1];
                if (nx < 3 || nx > 5) continue;
                if (color == 0 ? (ny < 7 || ny > 9) : (ny < 0 || ny > 2))
                    continue;
                int to = ny * 9 + nx;
                if (B[to] == EMPTY || FOE(B[to], color)) mv[n++] = i * 90 + to;
            }
        } else if (t == 4) { /* 将/帅：九宫内正交一步（飞将只入攻击判定） */
            for (int d = 0; d < 4; d++) {
                int nx = x + DIRS[d][0], ny = y + DIRS[d][1];
                if (nx < 3 || nx > 5) continue;
                if (color == 0 ? (ny < 7 || ny > 9) : (ny < 0 || ny > 2))
                    continue;
                int to = ny * 9 + nx;
                if (B[to] == EMPTY || FOE(B[to], color)) mv[n++] = i * 90 + to;
            }
        } else { /* 兵/卒 */
            int fwd = color == 0 ? -1 : 1;
            int ny = y + fwd;
            if (ny >= 0 && ny < 10) {
                int to = ny * 9 + x;
                if (B[to] == EMPTY || FOE(B[to], color)) mv[n++] = i * 90 + to;
            }
            if (color == 0 ? (y <= 4) : (y >= 5)) {
                if (x > 0) {
                    int to = y * 9 + x - 1;
                    if (B[to] == EMPTY || FOE(B[to], color)) mv[n++] = i * 90 + to;
                }
                if (x < 8) {
                    int to = y * 9 + x + 1;
                    if (B[to] == EMPTY || FOE(B[to], color)) mv[n++] = i * 90 + to;
                }
            }
        }
    }
    return n;
}

void bd_make(int move) {
    int frm = move / 90, to = move % 90;
    undo_cap[undo_sp] = B[to];
    undo_move[undo_sp] = move;
    undo_sp++;
    B[to] = B[frm];
    B[frm] = EMPTY;
}

void bd_unmake(void) {
    undo_sp--;
    int move = undo_move[undo_sp];
    int frm = move / 90, to = move % 90;
    B[frm] = B[to];
    B[to] = undo_cap[undo_sp];
}

/* 合法着生成：伪合法 → 排除吃将帅 → 落子实测自家将帅不被攻击。 */
int bd_gen(int color, int *moves_out) {
    int pseudo[256];
    int n = gen_pseudo(color, pseudo);
    int kp = king_sq(color);
    if (kp < 0) return 0;
    int out = 0;
    for (int i = 0; i < n; i++) {
        int move = pseudo[i];
        int frm = move / 90, to = move % 90;
        if (B[to] == 4 || B[to] == 11) continue; /* 不吃将帅 */
        bd_make(move);
        int nkp = (frm == kp) ? to : kp;
        if (!attacked(B, nkp, color ^ 1)) moves_out[out++] = move;
        bd_unmake();
    }
    return out;
}

long long bd_perft(int color, int depth) {
    if (depth == 0) return 1;
    int mv[256];
    int n = bd_gen(color, mv);
    if (depth == 1) return n;
    long long total = 0;
    for (int i = 0; i < n; i++) {
        bd_make(mv[i]);
        total += bd_perft(color ^ 1, depth - 1);
        bd_unmake();
    }
    return total;
}

int bd_eval(void) { return eval_board(B); }
