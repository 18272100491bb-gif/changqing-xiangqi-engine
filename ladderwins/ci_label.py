#!/usr/bin/env python3
"""r44 天梯 396 胜局标注单片。

口径和败/和那批一模一样：Pikafish latest，深度 16，单线程，
Hash 128，每个局面先清哈希，留前 6 手 PV。任务表按片号抽条分，
哪片都差不多重。
"""
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor

BIN = os.environ["PIKAFISH_BIN"]


def label_batch(tasks):
    proc = subprocess.Popen(
        [BIN], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        text=True, bufsize=1, cwd=os.path.dirname(BIN))

    def send(line):
        proc.stdin.write(line + "\n")
        proc.stdin.flush()

    def until(token):
        while True:
            line = proc.stdout.readline()
            if not line:
                raise RuntimeError("pikafish 提前退出了")
            if token in line:
                return

    send("uci")
    until("uciok")
    send("setoption name Threads value 1")
    send("setoption name Hash value 128")
    send("isready")
    until("readyok")

    out = {}
    for task in tasks:
        send("ucinewgame")
        send("setoption name Clear Hash")
        send("isready")
        until("readyok")
        send("position fen " + task["fen"])
        send("go depth %d" % task["depth"])
        cp = mate = None
        depth_seen = 0
        pv = []
        best = None
        while True:
            line = proc.stdout.readline()
            if not line:
                raise RuntimeError("pikafish 中途退出了")
            if line.startswith("info") and " score " in line:
                parts = line.split()
                try:
                    d = int(parts[parts.index("depth") + 1])
                    i = parts.index("score")
                    kind, val = parts[i + 1], int(parts[i + 2])
                except (ValueError, IndexError):
                    continue
                if d >= depth_seen:
                    depth_seen = d
                    cp, mate = (val, None) if kind == "cp" else (None, val)
                    if "pv" in parts:
                        pv = parts[parts.index("pv") + 1:]
            elif line.startswith("bestmove"):
                parts = line.split()
                best = parts[1] if len(parts) > 1 else "(none)"
                break
        out["%d|%s" % (task["depth"], task["fen"])] = {
            "cp_stm": cp, "mate_stm": mate, "bestmove": best,
            "depth": depth_seen, "pv": pv[:6]}
    proc.kill()
    return out


def main():
    shard, total = int(sys.argv[1]), int(sys.argv[2])
    here = os.path.dirname(os.path.abspath(__file__))
    tasks = json.load(open(os.path.join(here, "label-tasks.json")))[shard::total]
    procs = int(os.environ.get("LABEL_PROCS", "2"))
    print("shard %d/%d 局面 %d 进程 %d" % (shard, total, len(tasks), procs), flush=True)
    t0 = time.time()
    chunks = [tasks[i::procs] for i in range(procs)]
    labels = {}
    with ProcessPoolExecutor(max_workers=procs) as pool:
        for part in pool.map(label_batch, chunks):
            labels.update(part)
            print("已标 %d，%.0fs" % (len(labels), time.time() - t0), flush=True)
    assert len(labels) == len(tasks), (len(labels), len(tasks))
    out_dir = os.environ.get("OUT_DIR", here)
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "labels-shard%d.json" % shard), "w") as fh:
        json.dump(labels, fh)
    print("done %d %d %.0fs" % (shard, len(labels), time.time() - t0), flush=True)


if __name__ == "__main__":
    main()
