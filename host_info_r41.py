#!/usr/bin/env python3
"""记录主机型号 + 皮卡鱼 1 秒搜索量（不限强），供跨池口径对照。

我方固定节点，主机不影响我方棋力；对手 1 秒墙钟，CPU 快慢直接变
搜索量。这个数把"GitLab 小机和 Actions 主机差多少"从猜测变成实测。
用法：python3 host_info_r41.py <输出 json>
"""
import json, os, platform, subprocess, sys

out = sys.argv[1] if len(sys.argv) > 1 else 'host.json'
cpu = ''
try:
    for line in open('/proc/cpuinfo'):
        if line.startswith('model name'):
            cpu = line.split(':', 1)[1].strip()
            break
except OSError:
    pass

info = {'cpu_model': cpu, 'nproc': os.cpu_count(),
        'platform': platform.platform(),
        'ci_runner_tags': os.environ.get('CI_RUNNER_TAGS', ''),
        'ci_job_id': os.environ.get('CI_JOB_ID', '')}

bin_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        'pika-elo', 'pikafish')
if os.path.exists(bin_path):
    p = subprocess.Popen([bin_path], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, text=True,
                         cwd=os.path.dirname(bin_path))
    p.stdin.write('uci\nsetoption name Threads value 1\n'
                  'setoption name Hash value 128\nisready\n')
    p.stdin.flush()
    while 'readyok' not in p.stdout.readline():
        pass
    p.stdin.write('position startpos\ngo movetime 1000\n')
    p.stdin.flush()
    last = {}
    while True:
        line = p.stdout.readline()
        if line.startswith('info ') and ' nodes ' in line:
            toks = line.split()
            for k in ('depth', 'nodes', 'nps'):
                if k in toks:
                    last[k] = int(toks[toks.index(k) + 1])
        if line.startswith('bestmove'):
            break
    p.stdin.write('quit\n'); p.stdin.flush()
    p.wait(timeout=5)
    info['pikafish_1s_unlimited_startpos'] = last

with open(out, 'w') as f:
    json.dump(info, f, ensure_ascii=False, indent=1)
print(json.dumps(info, ensure_ascii=False))
