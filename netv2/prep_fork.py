#!/usr/bin/env python3
"""4,829 分叉局面 -> 反事实三元组(父/正招子/实走子),深度10本机补标,按局切分,泄漏核查。

为什么重标深度10,不直接用文件里的深度16分:v1 全部标签是深度10。只让战术层
用深标签,网络会在这类盘面上系统性喊得更大声,分差被深度差污染
(net-next-data-r41.md 第3节的结论,这里照用)。深度16分留着当验收参照
(零点乐观量、子局面真分差),不进训练目标。

切分:按来源局哈希,15% 的局整局进 fork-val(同 FEN 出现在多局时,任一局中 val
则该局面归 val)。fork-val 不进训练、也不选检查点,只量战术层学会没有。
泄漏:v1 train/val/holdout 的 FEN 和镜像全建索引;撞 val/holdout 的分叉行扔训练侧,
撞 train 的去重(那条信息训练集本来就有,重复行只会假装数据变多了)。
"""
import collections, hashlib, json, os, subprocess, sys, time
from multiprocessing import Pool
try:
    import numpy as np
except ImportError:
    np=None
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *

BASE = os.path.dirname(os.path.abspath(__file__))
R41 = os.path.expanduser('~/workspace/pikafish-training/round41')
PF = os.environ.get('PIKAFISH_BIN') or os.path.expanduser('~/workspace/pikafish-training/Pikafish/src/pikafish')  # worker 重 import 也得认 env

def is_val_game(g):
    h = int(hashlib.sha256(f"netv2-fork-val|{g}".encode()).hexdigest()[:8], 16)
    return h % 100 < 15

def label_batch(fens):
    p = subprocess.Popen([PF], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         text=True, bufsize=1, cwd=os.path.dirname(PF))
    def send(s): p.stdin.write(s + '\n'); p.stdin.flush()
    def wait(t):
        while True:
            l = p.stdout.readline()
            if not l: raise RuntimeError('pikafish exited')
            if t in l: return
    send('uci'); wait('uciok')
    send('setoption name Threads value 1'); send('setoption name Hash value 128')
    send('isready'); wait('readyok')
    out = {}
    for fen in fens:
        # 协议逐字沿用 v1 标注:每局面清哈希,深度10
        send('ucinewgame'); send('setoption name Clear Hash'); send('isready'); wait('readyok')
        send(f'position fen {fen}'); send('go depth 10')
        cp = mate = None; ld = 0; best = None
        while True:
            l = p.stdout.readline()
            if l.startswith('info') and ' score ' in l:
                a = l.split()
                try:
                    dd = int(a[a.index('depth')+1]); i = a.index('score')
                    k, v = a[i+1], int(a[i+2])
                except Exception: continue
                if dd >= ld: ld = dd; cp, mate = (v, None) if k == 'cp' else (None, v)
            if l.startswith('bestmove'):
                best = l.split()[1] if len(l.split()) > 1 else '(none)'; break
        out[fen] = dict(cp_stm=cp, mate_stm=mate, bestmove=best, depth=ld)
    p.kill()
    return out

def main():
    rows = [json.loads(l) for l in open(f'{R41}/root-recheck/results/positions-for-training.jsonl')]
    # 同 FEN 合并(246 条重复,多为开局同局面不同局)
    items = {}
    for r in rows:
        it = items.setdefault(r['fen'], dict(r, games=set(), tags=set()))
        it['games'].add(r['source_game']); it['tags'] |= set(r['tags'])
        if it.get('played') is None and r.get('played'):   # 重复开始行没实走,优先有实走的那份
            keep = (it['games'], it['tags']); it.update(r); it['games'], it['tags'] = keep
    items = list(items.values())
    for it in items:
        it['games'] = sorted(it['games']); it['tags'] = sorted(it['tags'])
        it['fork_val'] = any(is_val_game(g) for g in it['games'])
        pieces, side = parse_fen(it['fen'])
        it['side'] = side; it['parent_in_check'] = in_check(pieces, side)
        it['children'] = {}
        for name, mv in (('best', it.get('bestmove')), ('played', it.get('played'))):
            if mv and mv != '(none)':
                cp_, cs = apply_move(pieces, side, mv)
                it['children'][name] = dict(fen=to_fen(cp_, cs), move=mv,
                                            in_check=in_check(cp_, cs),
                                            capture=dict(pieces).get(
                                                (9-int(mv[3]))*9+(ord(mv[2])-97)) is not None)
    stats = dict(raw_rows=len(rows), unique_parents=len(items),
                 val_items=sum(it['fork_val'] for it in items),
                 games=len({g for it in items for g in it['games']}),
                 val_games=len({g for it in items if it['fork_val'] for g in it['games']
                                if is_val_game(g)}),
                 parent_in_check=sum(it['parent_in_check'] for it in items),
                 no_played=sum('played' not in it['children'] for it in items),
                 child_in_check={k: sum(it['children'].get(k, {}).get('in_check', False)
                                        for it in items) for k in ('best','played')},
                 child_capture={k: sum(it['children'].get(k, {}).get('capture', False)
                                       for it in items) for k in ('best','played')},
                 tags=dict(collections.Counter(t for it in items for t in it['tags'])),
                 phase=dict(collections.Counter(str(it.get('phase')) for it in items)))
    print(json.dumps(stats, ensure_ascii=False, indent=1), flush=True)

    # ---- 标注:父+子全部唯一 FEN,深度10,本机 3 进程 ----
    fens = sorted({it['fen'] for it in items} |
                  {c['fen'] for it in items for c in it['children'].values()})
    cache_path = os.path.join(BASE, 'fork-labels-d10.json')
    cache = json.load(open(cache_path)) if os.path.exists(cache_path) else {}
    todo = [f for f in fens if f not in cache]
    print(f'labels: total {len(fens)} cached {len(fens)-len(todo)} todo {len(todo)}', flush=True)
    if todo and '--no-label' not in sys.argv:
        t0 = time.time(); chunks = [todo[i::3] for i in range(3)]
        with Pool(3) as pool:
            for part in pool.imap_unordered(label_batch, chunks):
                cache.update(part)
                json.dump(cache, open(cache_path, 'w'))
                print(f'  labeled {len(cache)}  {time.time()-t0:.0f}s', flush=True)
    stats['labeled_fens'] = len(cache)
    json.dump(fens, open(os.path.join(BASE,'fork-fens-to-label.json'),'w'))
    if len(cache) >= len(fens):
        stats['label_depths'] = dict(collections.Counter(cache[f]['depth'] for f in fens))
        stats['mate_labels'] = sum(cache[f]['mate_stm'] is not None for f in fens)
        stats['no_bestmove'] = sum(cache[f]['bestmove'] in (None,'(none)') for f in fens)

    # ---- v1 泄漏索引(FEN key + 镜像 key) ----
    def index(npz, splits):
        d = np.load(npz); out = {}
        FR, SP, SD = d['feats_red'], d['split'], d['side']  # npz 下标重解压,先取出(前任卡在这)
        for i in range(len(SD)):
            if int(SP[i]) not in splits: continue
            pieces = pieces_from_raw_feats(FR[i]); side = int(SD[i])
            out[key_of(pieces, side)] = int(SP[i])
            out[key_of(mirror_pieces(pieces), side)] = int(SP[i])
        return out
    print('building v1 leakage index...', flush=True)
    tv = index(f'{R41}/small-net1/train-val.npz', (0, 1))
    ho = index(f'{R41}/small-net1/holdout-local.npz', (2, 3))
    leak = collections.Counter()
    for it in items:
        named = [('parent', it['fen'])] + [(k, c['fen']) for k, c in it['children'].items()]
        it['leak'] = {}
        for name, fen in named:
            pieces, side = parse_fen(fen); k = key_of(pieces, side)
            where = 'holdout' if k in ho else ('val' if tv.get(k) == 1 else
                                              'train' if k in tv else None)
            it['leak'][name] = where
            if where: leak[f'{name}:{where}:{"val" if it["fork_val"] else "train"}'] += 1
    stats['leakage_vs_v1_incl_mirror'] = dict(leak)
    json.dump(items, open(os.path.join(BASE, 'fork-items.json'), 'w'), ensure_ascii=False)
    json.dump(stats, open(os.path.join(BASE, 'fork-prep-stats.json'), 'w'),
              ensure_ascii=False, indent=1)
    print(json.dumps(stats, ensure_ascii=False, indent=1))

if __name__ == '__main__':
    main()
