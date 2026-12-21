import sys,subprocess,os
i=int(sys.argv[1])
os.environ['PROCS']='3'; os.environ['STEP']='15'; os.environ['OFF']=str(i)
subprocess.run([sys.executable,'-u','wave/qrun_shard.py','0','540',f'out/shard-c{i}.json'],check=True)
