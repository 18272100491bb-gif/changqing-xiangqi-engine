import importlib.util, json, os, sys, time, hashlib

BASE = os.path.dirname(os.path.abspath(__file__))
VERSIONS = ["engine_v514", "engine_v516r", "engine_v522", "engine_v528", "engine_v529"]
DEPTHS = [6, 8]
TIME_CAP = 120

def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

def main():
    s = int(sys.argv[1])
    recs = [json.loads(l) for l in open(os.path.join(BASE, "fens12.jsonl"))]
    rec = recs[s]
    fen = rec["fen"]
    out = open(os.path.join(BASE, f"out-{s}.json"), "w")
    mods = {v: load(os.path.join(BASE, "versions", v + ".py"), v) for v in VERSIONS}
    for p in (1, 2):
        for v in VERSIONS:
            m = mods[v]
            for d in DEPTHS:
                b, t = m.parse_fen(fen)
                eng = m.Engine(depth=d, time_limit=TIME_CAP, use_book=False)
                c0 = time.process_time(); w0 = time.time()
                try:
                    mv, sc = eng.best_move(b, t)
                    ms = m.move_to_uci(mv)
                except Exception as e:
                    ms, sc = None, None
                    err = f"{type(e).__name__}: {e}"
                else:
                    err = None
                cpu = time.process_time() - c0; wall = time.time() - w0
                row = {"version": v, "fen_id": rec["id"], "category": rec["category"],
                       "pass": p, "depth_nominal": d, "move": ms, "score": sc,
                       "nodes_actual": eng.nodes, "cpu_sec": round(cpu, 4),
                       "wall_sec": round(wall, 4),
                       "nps_cpu": int(eng.nodes / cpu) if cpu > 0 else None,
                       "capped": wall >= TIME_CAP - 1, "error": err,
                       "ci_job": os.environ.get("CI_JOB_ID"),
                       "runner": os.environ.get("CI_RUNNER_DESCRIPTION")}
                out.write(json.dumps(row) + "\n"); out.flush()
                print(row, flush=True)
    out.close()

if __name__ == "__main__":
    main()
