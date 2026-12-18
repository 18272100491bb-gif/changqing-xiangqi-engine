#!/usr/bin/env python3
"""按 jobs.json[IDX] 跑一片。jobs.json 随每一波的 push 进仓库，
CI 配置只认片号，命令长什么样以仓库里的清单为准。"""
import json, subprocess, sys, os

idx = int(sys.argv[1])
jobs = json.load(open('redbook_r44/jobs.json'))
job = jobs[idx]
print('JOB', idx, job, flush=True)
os.makedirs(f'out-{idx}', exist_ok=True)
subprocess.run(['bash', 'redbook_r44/setup.sh'] + (['elo'] if job.get('elo') else []),
               check=True)
for argv in job['cmds']:
    print('RUN', argv, flush=True)
    subprocess.run([sys.executable, '-u', 'redbook_r44/r44_book.py'] + argv, check=True)
print('SHARD DONE', idx, os.listdir(f'out-{idx}'), flush=True)
