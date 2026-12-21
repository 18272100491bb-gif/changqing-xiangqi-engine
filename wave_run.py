import sys,subprocess,os
i=int(sys.argv[1]); lo=30+i*26 if i<10 else 30+260+(i-10)*25; hi=lo+(26 if i<10 else 25)
os.environ['PROCS']='4'; os.environ['QUICK']='1'
subprocess.run([sys.executable,'-u','wave/run_shard.py',str(lo),str(hi),f'out-{i}/shard-{i}.json'],check=True)
