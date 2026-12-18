import json,os,sys,torch,numpy as np
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from train_v3 import Net,ARMS,DS,quiet_metrics,fork_metrics,extra_metrics,BASE
net=Net(ARMS['fold']); net.load_state_dict(torch.load(os.path.join(BASE,'v2-model.pt'),map_location='cpu')); net.eval()
d=np.load(os.path.join(BASE,'v1-features.npz')); fd=np.load(os.path.join(BASE,'fork-features.npz'))
meta=json.load(open(os.path.join(BASE,'fork-rows.json')))
ed=np.load(os.path.join(BASE,'extra-features.npz')); emeta=json.load(open(os.path.join(BASE,'extra-rows.json')))
va=DS(d,ARMS['fold'],d['split']==1)
res=dict(quiet=quiet_metrics(net,va),fork=fork_metrics(net,fd,ARMS['fold'],meta),extra=extra_metrics(net,ed,ARMS['fold'],emeta))
json.dump(res,open(os.path.join(BASE,'v2-baseline.json'),'w'),ensure_ascii=False,indent=1); print(json.dumps(res,ensure_ascii=False))
