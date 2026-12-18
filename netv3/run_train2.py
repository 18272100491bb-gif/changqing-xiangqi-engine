import sys,subprocess
jobs=[(5.0,7),(5.0,42),(5.0,20261217)]
w,s=jobs[int(sys.argv[1])]
subprocess.run([sys.executable,'-u','train_v3.py','--arm','fold','--seed',str(s),'--epochs','8','--fork-weight','4','--bait-weight',str(w),'--loss-weight','4','--threads','4','--out',f'runs/v3-bw{w}-s{s}'],check=True)
