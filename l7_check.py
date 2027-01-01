#!/usr/bin/env python3
"""第 7 层（限强选步层）候选集对照：本环境 pika-elo/pikafish vs 基准原始记录。

口径与 pikafish-b-multipv-supplement.md 逐字一致：同一批 12 个局面（取自
l7_reference.json 的 packaged 段，即原包二进制的原始记录）、Threads=1、
Hash=128、UCI_LimitStrength=true、UCI_Elo=2000、go nodes 120000；诊断用
MultiPV=4 只把内部已算好的候选集打全，不改变搜索。逐局提取第 7 层迭代
打印的完整候选（multipv 序、着法、cp/mate 分数、bound、seldepth、nodes、
整条 PV）逐项比，全等才算过。最终 bestmove 是加权随机抽取，不比对。

用法：python3 l7_check.py [pika-elo 目录] [l7_reference.json]
全过打印 L7 OK 12/12，任一局不符打印差异并 exit 1。
"""
import json, subprocess, sys, os

HERE = os.path.dirname(os.path.abspath(__file__))
PIKA_DIR = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, 'pika-elo')
REF_PATH = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, 'l7_reference.json')
PICK_DEPTH = 7


def run_position(binary, fen):
    cmds = [
        'uci',
        'setoption name Threads value 1',
        'setoption name Hash value 128',
        'setoption name UCI_LimitStrength value true',
        'setoption name UCI_Elo value 2000',
        'setoption name MultiPV value 4',
        'ucinewgame',
        f'position fen {fen}',
        'go nodes 120000',
    ]
    p = subprocess.Popen([binary], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         cwd=PIKA_DIR, text=True)
    p.stdin.write('\n'.join(cmds) + '\n')
    p.stdin.flush()
    lines = []
    for line in p.stdout:
        lines.append(line)
        if line.startswith('bestmove'):
            break
    try:
        p.stdin.write('quit\n'); p.stdin.flush()
        p.wait(timeout=30)
    except Exception:
        p.kill()
    layer = {}
    for line in lines:
        t = line.split()
        if len(t) < 4 or t[0] != 'info' or 'depth' not in t:
            continue
        try:
            d = int(t[t.index('depth') + 1])
        except (ValueError, IndexError):
            continue
        if d != PICK_DEPTH or 'multipv' not in t or 'pv' not in t:
            continue
        m = int(t[t.index('multipv') + 1])
        score_type = score = None
        if 'score' in t:
            si = t.index('score')
            score_type = t[si + 1]
            score = int(t[si + 2])
        bound = ''
        if 'lowerbound' in t: bound = 'lowerbound'
        if 'upperbound' in t: bound = 'upperbound'
        pv = t[t.index('pv') + 1:]
        layer[m] = {'multipv': m, 'move': pv[0], 'score_type': score_type,
                    'score': score, 'bound': bound,
                    'seldepth': int(t[t.index('seldepth') + 1]),
                    'nodes': int(t[t.index('nodes') + 1]), 'pv': pv}
    return [layer[k] for k in sorted(layer)]


def main():
    ref = json.load(open(REF_PATH))['packaged']
    binary = os.path.join(PIKA_DIR, 'pikafish')
    ok = 0
    for i, entry in enumerate(ref):
        got = run_position(binary, entry['fen'])
        want = entry['layer7']
        if got == want:
            ok += 1
            print(f'L7 pos {i}: OK ({len(want)} candidates)')
        else:
            print(f'L7 pos {i}: DIFF fen={entry["fen"]}')
            print(f'  want: {json.dumps(want)}')
            print(f'  got : {json.dumps(got)}')
    print(f'L7 {"OK" if ok == len(ref) else "FAIL"} {ok}/{len(ref)}')
    sys.exit(0 if ok == len(ref) else 1)


if __name__ == '__main__':
    main()
