import sys,subprocess,os
i=int(sys.argv[1]); lo=15+i*10; hi=lo+10
os.environ['PROCS']='2'
subprocess.run([sys.executable,'-u','wave/run_shard.py',str(lo),str(hi),f'out/shard-c{i}.json'],check=True)
