import sys,subprocess,os
jobs=[(1.0,7),(1.0,42),(1.0,20261217),(2.5,7),(2.5,42),(2.5,20261217)]
i=int(sys.argv[1])
if i==0: subprocess.run([sys.executable,'eval_v2_baseline.py'],check=True)
w,s=jobs[i]
subprocess.run([sys.executable,'-u','train_v3.py','--arm','fold','--seed',str(s),'--epochs','8',
 '--fork-weight','4','--bait-weight',str(w),'--loss-weight','4','--threads','4',
 '--out',f'runs/v3-bw{w}-s{s}'],check=True)
