/* 第三十四轮 C 核心可行性骨架：engine_v528.evaluate 的逐行 C 移植。
 * 口径 = 定版默认（EVAL_ABLATE 空、EVAL_NEW 空）：mob/knightbonus/pin/
 * hang/combo/advamp 全开，caprebate/deepknight 关。全部整数运算，
 * 与 Python 版逐项同语义；静态表由 gen_eval_tables.py 从 engine_v528
 * 同源生成（eval_tables.h）。
 * 棋盘编码：signed char[90]，-1=空，0..13 = R N B A K C P r n b a k c p。
 * 坐标 i = y*9 + x（y=0 黑方底线 … y=9 红方底线），与 Python 版一致。
 * 返回红方视角分（正=红优）。 */
#include "eval_tables.h"

int eval_board(const signed char *b) {
    unsigned char att_r[90] = {0}, att_b[90] = {0};
    int press_r = 0, press_b = 0;
    int attackers_r = 0, attackers_b = 0;
    int big_r = 0, big_b = 0;
    int support_r = 0, support_b = 0;
    int king_r = -1, king_b = -1;
    int i, k, ray_i, j;

    /* 第一趟：统计 + 攻击图（语义同 Python evaluate 首趟） */
    for (i = 0; i < 90; i++) {
        int p = b[i];
        if (p < 0) continue;
        int x = i % 9, y = i / 9;
        int red = p < 7;
        int t = red ? p : p - 7;
        unsigned char *att = red ? att_r : att_b;
        if (p == 4) king_r = i;
        if (p == 11) king_b = i;
        if (red) {
            if ((t == 0 || t == 1 || t == 5 || t == 6) &&
                x >= 2 && x <= 6 && y <= 3) press_b += 1;
            if (t == 0 || t == 1 || t == 5) {
                big_r += 1;
                if (y <= 4) {
                    attackers_r += 1;
                    if (t == 0 || t == 1) support_r = 1;
                }
            }
        } else {
            if ((t == 0 || t == 1 || t == 5 || t == 6) &&
                x >= 2 && x <= 6 && y >= 6) press_r += 1;
            if (t == 0 || t == 1 || t == 5) {
                big_b += 1;
                if (y >= 5) {
                    attackers_b += 1;
                    if (t == 0 || t == 1) support_b = 1;
                }
            }
        }
        if (t == 0 || t == 4) {           /* 车 / 将帅：射线至首子 */
            for (ray_i = 0; ray_i < 4; ray_i++) {
                for (j = 0; j < RAYLEN[i][ray_i]; j++) {
                    int to = RAYS[i][ray_i][j];
                    att[to] = 1;
                    if (b[to] >= 0) break;
                }
            }
        } else if (t == 5) {               /* 炮：隔一子 */
            for (ray_i = 0; ray_i < 4; ray_i++) {
                int screen = 0;
                for (j = 0; j < RAYLEN[i][ray_i]; j++) {
                    int to = RAYS[i][ray_i][j];
                    if (b[to] >= 0) {
                        if (screen) { att[to] = 1; break; }
                        screen = 1;
                    }
                }
            }
        } else if (t == 1) {               /* 马：蹩腿 */
            for (k = 0; k < KNIGHTN[i]; k++) {
                int to = KNIGHT[i][k][0], leg = KNIGHT[i][k][1];
                if (b[leg] < 0) att[to] = 1;
            }
        } else if (t == 6) {               /* 兵卒 */
            int ci = red ? 0 : 1;
            for (k = 0; k < PAWNDESTN[ci][i]; k++)
                att[PAWNDEST[ci][i][k]] = 1;
        }
    }

    /* 九宫实际威胁：press + 帅在五路时中路车/炮直瞄 */
    int threat_r = press_r, threat_b = press_b;
    if (king_r >= 0 && (king_r % 9) == 4) {
        int sq = king_r - 9, screens = 0;
        while (sq >= 0) {
            int q = b[sq];
            if (q >= 0) {
                if (screens == 0) {
                    if (q == 7) threat_r += 1;   /* 黑车 */
                    screens = 1;
                } else {
                    if (q == 12) threat_r += 1;  /* 黑炮 */
                    break;
                }
            }
            sq -= 9;
        }
    }
    if (king_b >= 0 && (king_b % 9) == 4) {
        int sq = king_b + 9, screens = 0;
        while (sq < 90) {
            int q = b[sq];
            if (q >= 0) {
                if (screens == 0) {
                    if (q == 0) threat_b += 1;   /* 红车 */
                    screens = 1;
                } else {
                    if (q == 5) threat_b += 1;   /* 红炮 */
                    break;
                }
            }
            sq += 9;
        }
    }

    int total_big = big_r + big_b;
    int opening = total_big >= 10;
    int score = 0;

    /* 第二趟：逐子计分 */
    for (i = 0; i < 90; i++) {
        int p = b[i];
        if (p < 0) continue;
        int x = i % 9, y = i / 9;
        int red = p < 7;
        int t = red ? p : p - 7;
        int threat = red ? threat_r : threat_b;
        int support = red ? support_r : support_b;
        int v = BASE[p][i];
        if (t == 1) {                      /* 马 */
            int mob = 0;
            for (k = 0; k < KNIGHTN[i]; k++) {
                int to = KNIGHT[i][k][0], leg = KNIGHT[i][k][1];
                if (b[leg] < 0) {
                    int q = b[to];
                    if (q < 0 || (red ? q >= 7 : q < 7)) mob += 1;
                }
            }
            v += mob * 9;
            if (red ? (y == 9) : (y == 0)) v -= opening ? 80 : 35;
            else if (opening) v += 70;
        } else if (t == 5) {               /* 炮 */
            int pen = CPEN[p][i];
            if (pen && !support) v -= pen;
        } else if (t == 0) {               /* 车 */
            int mob = 0;
            for (ray_i = 0; ray_i < 4; ray_i++) {
                for (j = 0; j < RAYLEN[i][ray_i]; j++) {
                    int to = RAYS[i][ray_i][j];
                    mob += 1;
                    if (b[to] >= 0) break;
                }
            }
            v += mob * 5;
            if (opening) v += RCORNER[p][i] ? -30 : 30;
        } else if (t == 2) {               /* 象/相 */
            if (total_big >= 8 && threat == 0 && BEARLY[p][i]) v -= 60;
            int corner = BBLOCK[p][i];
            if (corner >= 0 && b[corner] == (red ? 0 : 7)) v -= 65;
        } else if (t == 3) {               /* 士/仕 */
            if (threat >= 1) v += ABONUS[p][i];
            else if (total_big >= 8 && AEARLY[p][i]) v -= 80;
        } else if (t == 4) {               /* 将/帅 */
            if (x == 4 && threat >= 1) v -= (threat == 1 ? 100 : 200);
            if (total_big >= 7 && !KHOME[p][i]) v -= 280;
            else if (total_big <= 4 && threat == 0) v += KADV[p][i];
        }
        score += red ? v : -v;
    }

    /* 牵制：己方大子挡在帅与对方车/炮之间 */
    {
        const int kings[2] = {king_r, king_b};
        for (int s = 0; s < 2; s++) {
            int kp = kings[s];
            if (kp < 0) continue;
            int sign = (s == 0) ? 1 : -1;
            for (ray_i = 0; ray_i < 4; ray_i++) {
                int first = -2;
                for (j = 0; j < RAYLEN[kp][ray_i]; j++) {
                    int to = RAYS[kp][ray_i][j];
                    int q = b[to];
                    if (q >= 0) {
                        if (first == -2) {
                            first = q;
                        } else {
                            int opp_rc = (s == 0) ? (q == 7 || q == 12)
                                                  : (q == 0 || q == 5);
                            int own_big = (s == 0)
                                ? (first == 0 || first == 1 || first == 5)
                                : (first == 7 || first == 8 || first == 12);
                            if (opp_rc && own_big)
                                score -= sign * ((q == 0 || q == 7) ? 90 : 60);
                            break;
                        }
                    }
                }
            }
        }
    }

    /* 悬子惩罚 */
    for (i = 0; i < 90; i++) {
        int p = b[i];
        if (p < 0) continue;
        if (p == 0 || p == 1 || p == 5) {
            if (att_b[i] && !att_r[i]) score -= HANGPEN[p];
        } else if (p == 7 || p == 8 || p == 12) {
            if (att_r[i] && !att_b[i]) score += HANGPEN[p];
        }
    }

    /* 组合进攻 */
    if (attackers_r >= 2) score += (attackers_r - 1) * 70;
    if (attackers_b >= 2) score -= (attackers_b - 1) * 70;

    /* 九宫安全（v5.14 去泡沫后仅剩中路罚与逃逸格） */
    {
        const int kps[2] = {king_r, king_b};
        const int ths[2] = {threat_r, threat_b};
        for (int s = 0; s < 2; s++) {
            int kp = kps[s];
            if (kp < 0) continue;
            int sign = (s == 0) ? 1 : -1;
            int ci = (s == 0) ? 0 : 1;
            if ((kp % 9) == 4 && total_big <= 6 && ths[s] >= 1)
                score -= sign * 170;
            int escapes = 0;
            for (k = 0; k < KINGDESTN[ci][kp]; k++)
                if (b[KINGDEST[ci][kp][k]] < 0) escapes += 1;
            score += sign * escapes * 20;
        }
    }

    /* 优势放大 */
    if (score > 300) score += attackers_r * 15;
    else if (score < -300) score -= attackers_b * 15;

    return score;
}
