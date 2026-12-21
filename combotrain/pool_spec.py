"""合流15%生产池子(纯numpy,本机可验;train_join15.py和verify_pool.py共用同一份)。

口径照合体先例(train/prereg.md):旧教材+分叉固定x8,叶面加在上面,按批次占比转译,
不搬诊断的旧x41+叶x6。基数 469,781x8=3,758,248;叶面合流120,858(真人10万+自对弈20,858)。
整数遍数都落不进15%:x5=13.852%,x6=16.174%。x5.5=15.029%,跟诊断JOIN15的15.01%差0.02个
百分点;半份按来源x层(H/M/Q)分层定种子抽,各种子共用同一半份,免得种子间多一个方差源。
"""
import numpy as np

N_BASE, N_SELF, N_HUM = 459216 + 10565, 20858, 100000
BS = 8192
HALF_SEED = 20261220

def _half(layers, rng):
    """每层抽一半(奇数层用最大余数凑总半数),返回层内下标。"""
    strata = {x: np.where(layers == x)[0] for x in 'HMQ'}
    want = len(layers) // 2
    take = {x: len(v) // 2 for x, v in strata.items()}
    # 余数大的层先补1(只有奇数层有余数)
    for x in sorted(strata, key=lambda x: -(len(strata[x]) % 2)):
        if sum(take.values()) >= want:
            break
        if len(strata[x]) % 2:
            take[x] += 1
    assert sum(take.values()) == want, take
    return np.concatenate([rng.choice(strata[x], take[x], replace=False) for x in 'HMQ'])

def build_pool(self_layer, hum_layer):
    assert len(self_layer) == N_SELF and len(hum_layer) == N_HUM
    rng = np.random.default_rng(HALF_SEED)
    self_idx = N_BASE + np.arange(N_SELF)
    hum_idx = N_BASE + N_SELF + np.arange(N_HUM)
    leaf = np.concatenate([self_idx, hum_idx])
    half = np.concatenate([self_idx[_half(self_layer, rng)], hum_idx[_half(hum_layer, rng)]])
    pool = np.concatenate([np.arange(N_BASE)] * 8 + [leaf] * 5 + [half])
    return pool, half

def stats(pool, half):
    n_leaf = int((pool >= N_BASE).sum())
    return dict(pool_rows=int(len(pool)), base_rows=int(len(pool) - n_leaf), leaf_rows=n_leaf,
                leaf_share=n_leaf / len(pool), half_rows=int(len(half)),
                steps=int(-(-len(pool) // BS)), per_leaf=n_leaf / (N_SELF + N_HUM),
                per_base=8.0,
                loss_weighted_leaf_share=n_leaf / (8 * (459216 + 4 * 10565) + n_leaf))
