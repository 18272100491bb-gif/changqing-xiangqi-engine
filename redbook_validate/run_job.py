#!/usr/bin/env python3
"""按 jobs.json[IDX] 跑一片（照 redbook_r44/run_job.py 的路子）。
jobs.json 随每一波的 push 进仓库，三池 CI 配置只认片号，
命令长什么样以仓库里的清单为准——门怎么分池，配置就怎么生成，
脚本本身一份，不在三池之间抄三遍。"""
import json, os, subprocess, sys, time

idx = int(sys.argv[1])
jobs = json.load(open('redbook_validate/jobs.json'))
job = jobs[idx]
print('JOB', idx, job, 'nproc', os.cpu_count(), flush=True)
os.makedirs(f'out-{idx}', exist_ok=True)
# setup 要下皮卡鱼发布包，网络抖一下整片就废（blackexit 片15 先例），重试三次
for attempt in range(3):
    r = subprocess.run(['bash', 'redbook_validate/setup.sh'])
    if r.returncode == 0:
        break
    print('setup fail attempt', attempt, r.returncode, flush=True)
    time.sleep(10)
else:
    sys.exit('setup 三次都失败')
for argv in job['cmds']:
    print('RUN', argv, flush=True)
    subprocess.run([sys.executable, '-u'] + argv, check=True)
print('SHARD DONE', idx, sorted(os.listdir(f'out-{idx}')), flush=True)
