import json,hashlib,os
B=2016597  # B_ladder/3
base=dict(depth=99,time_limit=None,tt_mode='flat',mate_scan=True,use_book=False,node_budget=B,
 tmfix=True,qsfix=True,lazyeval=False,rootfix=True,rootreserve=False,nnue=True,
 nnue_weights='small-net1.bin',nnue_incremental=True,rep_split=False)
fp={'depth':5,'positions':["rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C5C1/9/RNBAKABNR w","r1bakab1r/9/1cn4c1/p1p1p1p1p/9/9/P1P1P1P1P/1C2C4/9/RNBAKABNR w","rnbakabnr/9/1c5c1/p1p1p1p1p/9/2P3P2/P3P3P/1C5C1/9/RNBAKABNR w"],'nodes':[96838,46858,68364]}
files=['csearch.c','nnue.c','eval_c.c','eval_tables.h','cboard.c','zobrist_tables.h','cengine.py','r42_bank_openings.json','match_runner.py','engine_v516r.py','small-net1.bin','run_r42_bank_confirm.py']
m={'match_id':'r42-node-bank-confirm','file_prefix':'gbank42',
 'criterion':'节点银行确认赛(预注册,开赛前定死): BANK vs CTL 同开局配对红黑互换,1200对=2400局,每手名义2016597节点(天梯B/3),BANK跨步守恒(总节点<=名义+2048级检查点误差,赛后审计每局总节点比),CTL固定。判据:BANK得分率点估计>=51.5% 且按对bootstrap 95% CI下界>50% 才算过;点估计<50.5%砍;中间灰区不翻默认。胜/和/负分开报,分红黑。重复分向两臂都关(归因干净)。探针依据:同手内复核/渴望窗实测零收益,软停省9.6%节点零亏分,触发手白送2B赚+5/+20cp——银行是把这两块拼起来,本赛验的是拼法本身。',
 'pairs':1200,'node_budget':B,'time_limit':None,'openings_file':'r42_bank_openings.json',
 'files_sha256':{f:hashlib.sha256(open(f,'rb').read()).hexdigest() for f in files},
 'arms':{'NN':{'kwargs':{**base,'node_bank':True},'fingerprint':fp},
         'CTL':{'kwargs':{**base,'node_bank':False},'fingerprint':fp}}}
json.dump(m,open('r42_bank_manifest.json','w'),ensure_ascii=False,indent=1)
print('written')
