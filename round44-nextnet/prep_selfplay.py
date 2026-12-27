#!/usr/bin/env python3
"""CNB 自对弈收口审计 + 特征备料。

输入可以是浏览器下载的 result-selfplay*.tar.gz，也可以是解开后的目录。
先跑 --audit-only 看全量是否干净；正式备料时去掉这个参数，脚本才会载入
引擎 C 特征并写 selfplay-features.npz。特征口径逐字沿用 contrast-train，
开工仍先对拍现役 hum 500 行。

去重按左右镜像归一化 FEN：自对弈内部、真人对照 48,015 行、自带
blocklist 三边一起查。任何外部撞车都删自对弈整行/整对，考卷不让步；
内部跨 train/holdout 时删训练边，同边保留对照叶优先。
"""
import argparse, collections, ctypes, gzip, hashlib, json, os, sys, tarfile
from pathlib import Path

import numpy as np

B = Path(__file__).resolve().parent
R = Path.home() / "workspace/pikafish-training"
I = R / "round44/combo/initiative"
sys.path.insert(0, str(R / "round42/netv2"))
sys.path.insert(0, str(I))
from common import parse_fen, feats, to_fen, mirror_pieces  # noqa: E402


def canon(fen):
    pieces, side = parse_fen(fen)
    return min(to_fen(pieces, side), to_fen(mirror_pieces(pieces), side))


def load_input(path):
    rows, summaries, total = [], [], None
    if path.is_dir():
        datasets = sorted(path.rglob("wave-*/dataset.jsonl.gz"))
        for f in datasets:
            rows += [json.loads(x) for x in gzip.open(f, "rt")]
            summaries.append(json.loads((f.parent / "summary.json").read_text()))
        candidates = [path / "out/summary.json", path / "summary.json"]
        total = next((json.loads(p.read_text()) for p in candidates if p.exists()), None)
        sources = [str(p) for p in datasets]
    else:
        with tarfile.open(path, "r:gz") as t:
            members = {m.name: m for m in t.getmembers()}
            datasets = sorted(n for n in members if "/wave-" in n and n.endswith("/dataset.jsonl.gz"))
            for name in datasets:
                raw = t.extractfile(members[name]).read()
                rows += [json.loads(x) for x in gzip.decompress(raw).decode().splitlines()]
                sname = name.rsplit("/", 1)[0] + "/summary.json"
                summaries.append(json.loads(t.extractfile(members[sname]).read()))
            if "out/summary.json" in members:
                total = json.loads(t.extractfile(members["out/summary.json"]).read())
            sources = datasets
    if not rows or not summaries:
        raise SystemExit(f"输入里没找到 wave-*/dataset.jsonl.gz：{path}")
    return rows, summaries, total, sources


def sha256(path):
    if not path.is_file():
        return None
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def audit_and_dedup(rows, summaries, total):
    assert len({r["id"] for r in rows}) == len(rows), "自对弈 id 有重复"
    assert all(r["depth"] == 16 for r in rows), "标签深度不是全 16"
    assert all(r.get("mate_stm") is None for r in rows), "数据里混进杀棋标签"
    assert sum(s["rows"] for s in summaries) == len(rows), "各波 summary 行数对不上 dataset"
    if total:
        assert total["waves"] == len(summaries), "总 summary 波数对不上"
        assert total["rows"] == len(rows), "总 summary 行数对不上"
        assert total["games"] == sum(s["games"] for s in summaries), "总 summary 局数对不上"

    byid = {r["id"]: r for r in rows}
    pair = collections.defaultdict(list)
    for r in rows:
        if r.get("pair_id"):
            pair[r["pair_id"]].append(r["id"])
    bad_pairs = {k: v for k, v in pair.items() if len(v) != 2}
    assert not bad_pairs, f"对照对不完整：{list(bad_pairs.items())[:5]}"
    mate = {}
    for v in pair.values():
        mate[v[0]], mate[v[1]] = v[1], v[0]

    contrast_path = R / "round44/combo/cnb-data/contrast-result/out/dataset.jsonl.gz"
    contrast = [json.loads(x) for x in gzip.open(contrast_path, "rt")]
    assert len(contrast) == 48015
    contrast_by_canon = collections.defaultdict(list)
    for r in contrast:
        contrast_by_canon[canon(r["fen"])].append(r)
    blocklist = set(json.load(gzip.open(
        R / "round44/combo/cnb-data/selfplay-pkg/blocklist.json.gz", "rt")))

    for r in rows:
        r["_canon"] = canon(r["fen"])
    drop = {}

    def drop_whole(r, why):
        drop.setdefault(r["id"], why)
        if r["id"] in mate:
            drop.setdefault(mate[r["id"]], why + "+配对叶")

    external = collections.Counter()
    for r in rows:
        if r["_canon"] in blocklist:
            external["blocklist_rows"] += 1
            drop_whole(r, "撞blocklist")
        hits = contrast_by_canon.get(r["_canon"], [])
        if hits:
            external["contrast_rows"] += 1
            for h in hits:
                external[f"contrast_{h['split']}_{h['role']}"] += 1
            drop_whole(r, "撞真人对照")

    groups = collections.defaultdict(list)
    for r in rows:
        if r["id"] not in drop:
            groups[r["_canon"]].append(r)
    n_cross = n_cp_conflict = 0
    for fen, g in groups.items():
        if len(g) < 2:
            continue
        if len({r["cp_stm"] for r in g}) != 1:
            n_cp_conflict += 1
            for r in g:
                drop_whole(r, "同局面标签冲突")
            continue
        if len({r["split"] for r in g}) > 1:
            n_cross += 1
            for r in g:
                if r["split"] == "train":
                    drop_whole(r, "跨边组训练边")
            g = [r for r in g if r["split"] == "holdout" and r["id"] not in drop]
            if len(g) < 2:
                continue
        g = sorted(g, key=lambda r: (r["role"] == "quiet", r["id"]))
        for r in g[1:]:
            drop_whole(r, "同边重复")

    keep = [r for r in rows if r["id"] not in drop]
    assert len({r["_canon"] for r in keep}) == len(keep), "去重后归一化 FEN 仍不唯一"
    assert not any(r["_canon"] in blocklist or r["_canon"] in contrast_by_canon for r in keep)
    kp = collections.Counter(r["pair_id"] for r in keep if r.get("pair_id"))
    assert all(v == 2 for v in kp.values()), "去重后对照对不完整"

    audit = dict(
        waves=len(summaries),
        games_in_summaries=sum(s["games"] for s in summaries),
        games_in_rows=len({r["game_id"] for r in rows}),
        core_hours_spent=(total or {}).get("core_hours_spent"),
        budget=(total or {}).get("budget"),
        summary_updated=(total or {}).get("updated"),
        rows_in=len(rows),
        depth=dict(collections.Counter(r["depth"] for r in rows)),
        mate_rows=sum(r.get("mate_stm") is not None for r in rows),
        exact_fen_unique=len({r["fen"] for r in rows}),
        canon_fen_unique_in=len({r["_canon"] for r in rows}),
        contrast_rows_checked=len(contrast),
        blocklist_size=len(blocklist),
        external_hits=dict(external),
        internal_dup_groups=sum(1 for g in groups.values() if len(g) > 1),
        cross_split_groups=n_cross,
        cp_conflict_groups=n_cp_conflict,
        dropped=len(drop),
        drop_reasons=dict(collections.Counter(drop.values())),
        dropped_by_split_role={
            str(k): v for k, v in collections.Counter(
                (byid[i]["split"], byid[i]["role"]) for i in drop).items()},
        keep={str(k): v for k, v in collections.Counter(
            (r["split"], r["role"]) for r in keep).items()},
        keep_total=len(keep),
        pairs_keep={s: int(sum(1 for r in keep if r["split"] == s and r["role"] == "capture_leaf"))
                    for s in ("train", "holdout")},
        abs_cp_over_1200=sum(abs(r["cp_stm"]) > 1200 for r in keep),
    )
    return keep, audit


def build_features(keep):
    from features import board_from_fen, lib

    L = lib()
    assert L.cs_nnue_load(str(I / "engine/initiative-net.bin").encode()) == 0

    def cfeats(board, stm):
        ids = (ctypes.c_int * 720)(); dense = (ctypes.c_int * 54)()
        n = L.cs_threat_feats(board.tobytes(), int(stm), ids, dense, 0)
        return [ids[i] for i in range(n)], [dense[i] for i in range(54)]

    slim = np.load(R / "round44/combo/prod-join15/slim-join15.npz")
    data = np.load(I / "initiative-data.npz"); X = np.load(I / "initiative-X.npz")
    rng = np.random.default_rng(7)
    chk = rng.choice(len(slim["hum__side"]), 500, replace=False)
    for i in chk:
        sp, dn = cfeats(data["hum__boards"][i], slim["hum__side"][i])
        assert sorted(sp) == sorted(int(v) for v in slim["hum__sparse"][i] if v < 177), ("sparse", i)
        assert dn[:24] == [int(v) for v in slim["hum__dense"][i]], ("dense24", i)
        assert dn[24:] == [int(v) for v in X["hum__X"][i]], ("init30", i)
    print("对拍 OK: hum 500 行 sparse/dense54 逐位一致", flush=True)

    out = {}
    for name, split in (("sp", "train"), ("spho", "holdout")):
        rs = [r for r in keep if r["split"] == split]
        n = len(rs)
        fr = np.full((n, 32), 700, np.int16); fb = np.full((n, 32), 700, np.int16)
        side = np.zeros(n, np.int64); dn = np.zeros((n, 54), np.float32); sps = []
        for i, r in enumerate(rs):
            pieces, sd = parse_fen(r["fen"])
            assert sd == (0 if r["side"] == "r" else 1)
            side[i] = sd
            a = feats(pieces, 0, "fold"); b = feats(pieces, 1, "fold")
            fr[i, :len(a)] = a; fb[i, :len(b)] = b
            sp, d = cfeats(board_from_fen(r["fen"]), sd); sps.append(sp); dn[i] = d
        W = max(len(s) for s in sps); spm = np.full((n, W), 177, np.int16)
        for i, s in enumerate(sps):
            spm[i, :len(s)] = s
        cp = np.array([r["cp_stm"] if r["side"] == "r" else -r["cp_stm"] for r in rs], float)
        out[f"{name}__fold_r"] = fr; out[f"{name}__fold_b"] = fb; out[f"{name}__side"] = side
        out[f"{name}__sparse"] = spm; out[f"{name}__dense54"] = dn; out[f"{name}__cp"] = cp
        out[f"{name}__role"] = np.array([r["role"] for r in rs])
        print(name, n, "sparse width", W, flush=True)
        if name == "spho":
            json.dump([{k: r.get(k) for k in (
                "id", "pair_id", "role", "game_id", "ply", "phase", "side",
                "cp_stm", "parent_fen", "capture_see")} for r in rs],
                open(B / "spho-meta.json", "w"), ensure_ascii=False)
    np.savez_compressed(B / "selfplay-features.npz", **out)
    return B / "selfplay-features.npz"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input", help="result-selfplay*.tar.gz 或解开后的目录")
    ap.add_argument("--audit-only", action="store_true")
    ap.add_argument("--audit-out", default=str(B / "selfplay-audit.json"))
    a = ap.parse_args()
    path = Path(a.input).expanduser().resolve()
    rows, summaries, total, sources = load_input(path)
    keep, audit = audit_and_dedup(rows, summaries, total)
    audit.update(input=str(path), input_sha256=sha256(path), datasets=sources,
                 audit_only=a.audit_only)
    print(json.dumps(audit, ensure_ascii=False, indent=1), flush=True)
    Path(a.audit_out).write_text(json.dumps(audit, ensure_ascii=False, indent=1) + "\n")
    if not a.audit_only:
        out = build_features(keep)
        print("saved", out, out.stat().st_size)


if __name__ == "__main__":
    main()
