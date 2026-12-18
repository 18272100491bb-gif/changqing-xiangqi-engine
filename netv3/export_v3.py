import json,struct,os,sys,torch
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from train_v3 import Net,ARMS,BASE,S
from common import *
name='v3-bw2.5-s20261217'
net=Net(ARMS['fold']); net.load_state_dict(torch.load(f'{BASE}/v3-model.pt',map_location='cpu')); net.eval(); sd=net.state_dict()
with open(f'{BASE}/small-net3.bin','wb') as f:
    f.write(b'CQNN2\0\0\0'); f.write(struct.pack('<5if',2,700,128,32,32,1120.0))
    for k in ('ft.weight','ft_bias','l1.weight','l1.bias','l2.weight','l2.bias','out.weight','out.bias'):
        a=sd[k].numpy().astype('<f4')
        if k=='ft.weight': a=a[:700]
        if k=='out.weight': a=a.reshape(32)
        f.write(a.tobytes())
def score_red(fen):
    pc,side=parse_fen(fen)
    def pad(v): return torch.tensor([v+[700]*(32-len(v))])
    with torch.no_grad(): raw=float(net(pad(feats(pc,0,'fold')),pad(feats(pc,1,'fold')),torch.tensor([side])))
    return S*raw if side==0 else -S*raw
refs_old=json.load(open(f'{BASE}/../ref-vectors-v2.json'))['refs']
refs=[]
for r in refs_old:
    refs.append(dict(fen=r['fen'],score_red=score_red(r['fen']),mirror_fen=r['mirror_fen'],mirror_score_red=score_red(r['mirror_fen'])))
    assert abs(refs[-1]['score_red']-refs[-1]['mirror_score_red'])<1e-3
json.dump(dict(model=name,refs=refs),open(f'{BASE}/ref-vectors-v3.json','w'),ensure_ascii=False,indent=1)
print(name,os.path.getsize(f'{BASE}/small-net3.bin'),[round(r['score_red'],1) for r in refs])
