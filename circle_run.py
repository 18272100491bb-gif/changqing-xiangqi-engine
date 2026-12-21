import sys,subprocess,os
i=int(sys.argv[1])
os.environ.update(PROCS='3',STEP='15',OFF=str(i),ARMS='m150:5,m50:6')
subprocess.run([sys.executable,'-u','wave/qrun_shard.py','0','540',f'out/shard-c{i}.json'],check=True)
