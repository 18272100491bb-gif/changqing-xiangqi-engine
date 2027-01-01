#!/usr/bin/env python3
"""第三十五轮取证：三十四轮确认赛 v5.28 臂的 completed_depth 分布。

背景：参谋（Sonnet）指出确认赛可能"问错了问题"——v5.28 的改动买的是
速度，但若深度硬顶 6 使迭代加深从未超过 6，速度便无处兑换，该场测的
只是"固定深度下剪枝的代价"。三十四轮 runner 未落盘逐手 completed_depth
（best_move 的 last_stats 被丢弃），无法直接查日志，故沿该臂真实棋谱的
局面、同口径（Engine(depth=6, time_limit=6.0, tt_mode='flat',
mate_scan=True)，每局一实例，与原 runner 同构造）重演：每到我方回合，
对棋谱当时的局面调用 best_move 并记录 last_stats 的 completed_depth /
seconds / nodes / book，然后仍按棋谱原着法继续。重演的软停结果受本机
速度影响，分布只作量级证据；"是否超过 6"另有代码结构证明（迭代加深
循环 for d in range(1, self.depth+1)，depth=6）。

env: COLOR=red|black、IDX_FROM、IDX_TO（按 game_index 取样，含头不含尾）
输入棋谱在 GAMES_DIR（默认 ~/workspace/pikafish-training/round34，
Actions 上由工作流从 artifact 复制不可得——故工作流直接内嵌棋谱文件
为 repo 外挂载：见 forensic-r35.yml，棋谱 moves 列表以 JSON 传入）。
简化：脚本读 env GAMES_JSON（一个 [{game_index, our_color, moves}] 的
文件），由 prep 脚本从 round34 棋谱抽取。
"""
import json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine_v528 as ev
import run_stage3_v514 as s3


def replay(game):
    color = game['our_color']
    moves = game['moves']
    ours = ev.Engine(depth=6, time_limit=6.0, tt_mode='flat', mate_scan=True)
    seen = {}
    recs = []
    for k in range(len(moves)):
        board = s3.board_after(moves[:k])
        turn = 'r' if k % 2 == 0 else 'b'
        key = ev.to_fen(board, turn)
        seen[key] = seen.get(key, 0) + 1
        if turn == ('r' if color == 'red' else 'b') and k > 0:
            ours.best_move(board, turn, seen=set(seen))
            st = ours.last_stats
            recs.append({'game_index': game['game_index'], 'ply': k + 1,
                         'completed_depth': st.get('completed_depth'),
                         'seconds': st.get('seconds'),
                         'nodes': st.get('nodes'),
                         'book': bool(st.get('book'))})
    return recs


def main():
    games = json.load(open(os.environ['GAMES_JSON']))
    color = os.environ['COLOR']
    lo, hi = int(os.environ['IDX_FROM']), int(os.environ['IDX_TO'])
    sel = [g for g in games
           if g['our_color'] == color and lo <= g['game_index'] < hi]
    out = []
    for g in sel:
        recs = replay(g)
        out.extend(recs)
        print(f"forensic {color} game {g['game_index']}: {len(recs)} recs",
              flush=True)
    fn = f'forensic35-{color}-{lo}-{hi}.json'
    with open(fn, 'w') as f:
        json.dump(out, f)
    print(f'wrote {fn}: {len(out)} records')


if __name__ == '__main__':
    main()
