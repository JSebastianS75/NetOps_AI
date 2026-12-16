import csv, json, os, subprocess, threading, time
from collections import defaultdict, deque
from itertools import permutations
import joblib
import networkx as nx
import numpy as np
import pandas as pd
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
from routing import RYU, N, HOST_PORT, add_flow, clear_flows, session
from collector import INFO, port_map, read_ports

CONTROLLER = {"ip": "192.168.56.103", "of_port": 6653, "rest": RYU}
ML_REFRESH = 10  # segundos entre recalculos en modo ml
POLL = 2         # segundos entre lecturas de estadisticas
BASE_LINKS = sorted({tuple(sorted((a, b))) for (a, b) in INFO.keys()})
LOG_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "logs"))

bundle = joblib.load("model.joblib")
MODEL, FEATURES = bundle["model"], bundle["features"]

# Registro experimental controlado
RECORD_DATASET = os.environ.get("KDN_RECORD_DATASET", "0") == "1"
LOG = None
LOGW = None

if RECORD_DATASET:
    _new = not os.path.exists("dataset.csv") or os.path.getsize("dataset.csv") == 0
    LOG = open("dataset.csv", "a", newline="")
    LOGW = csv.writer(LOG)
    if _new:
        LOGW.writerow(["ts", "src", "dst", "bw", "delay", "tx_mbps", "util",
                        "tx_pkts", "drops"])
        LOG.flush()

app = Flask(__name__, static_folder='static')
CORS(app)
lock = threading.Lock()

hist = defaultdict(lambda: deque(maxlen=6))  # (a,b) -> [(util, pkts, drops)]
state = {"algo": "hops", "util": {}, "pred": {}, "paths": {}, "pm": {},
         "last_install": 0, "installing": False, "down_links": []}


def _active_undirected(pm: dict) -> set:
    return {tuple(sorted((d, nb))) for (d, _), nb in pm.items() if (d, nb) in INFO}


def _tail_jsonl(filename: str, limit: int = 12) -> list:
    path = os.path.join(LOG_DIR, filename)
    if not os.path.exists(path):
        return []
    items = []
    try:
        with open(path, "r", encoding="utf-8") as fh:
            for line in fh.readlines()[-limit:]:
                line = line.strip()
                if not line:
                    continue
                try:
                    items.append(json.loads(line))
                except Exception:
                    items.append({"raw": line})
    except Exception:
        return []
    return list(reversed(items))


# ---------- pesos y rutas ----------
def weight(algo, a, b):
    bw, delay = INFO[(a, b)]
    if algo == "hops":
        return 1.0
    if algo == "bw":
        return 100.0 / bw
    p = min(state["pred"].get((a, b), 0.0), 0.95)  # ml
    return delay / (1.0 - p)


def build_graph(algo):
    G = nx.DiGraph()
    for (d, p), nb in state["pm"].items():
        G.add_edge(d, nb, port=p, weight=weight(algo, d, nb))
    return G


def install(algo, full=False):
    try:
        pm_now = port_map()
        if pm_now:
            state["ports"] = pm_now
    except Exception:
        pass
    with lock:
        state["installing"] = True
        G = build_graph(algo)
        changed = 0
        for s, d in permutations(range(1, N + 1), 2):
            try:
                path = nx.dijkstra_path(G, s, d, weight="weight")
            except (nx.NetworkXNoPath, nx.NodeNotFound):
                state["paths"].pop((s, d), None)
                continue
            if not full and state["paths"].get((s, d)) == path:
                continue
            for i, sw in enumerate(path):
                out = HOST_PORT if sw == d else G[sw][path[i + 1]]["port"]
                add_flow(sw, s, d, out)
            state["paths"][(s, d)] = path
            changed += 1
        state["algo"] = algo
        state["last_install"] = time.time()
        state["installing"] = False
        print(f"[{time.strftime('%H:%M:%S')}] algoritmo={algo} rutas cambiadas={changed}")
        return changed


# ---------- monitoreo + prediccion ----------
def predict():
    active_dirs = {(d, nb) for (d, _), nb in state["pm"].items()}
    rows, keys = [], []
    for k, h in list(hist.items()):
        if k not in active_dirs:
            state["util"].pop(k, None)
            state["pred"].pop(k, None)
            continue
        if len(h) < 4:
            continue
        u = [x[0] for x in h]
        rows.append({
            "util": u[-1],
            "util_l1": u[-2],
            "util_l2": u[-3],
            "util_l3": u[-4],
            "util_ma5": float(np.mean(u[-5:])),
            "tx_pkts": h[-1][1],
            "drops": h[-1][2],
            "bw": INFO[k][0],
            "delay": INFO[k][1]
        })
        keys.append(k)
    if rows:
        preds = MODEL.predict(pd.DataFrame(rows)[FEATURES])
        state["pred"] = {
            k: float(np.clip(v, 0, 1.2))
            for k, v in zip(keys, preds)
        }
        state["util"] = {
            k: h[-1][0]
            for k, h in hist.items() if h and k in active_dirs
        }


def monitor():
    prev, pt = read_ports(), time.time()
    prev_edges = _active_undirected(state["pm"])
    while True:
        time.sleep(POLL)
        try:
            new_pm = port_map()
            state["pm"] = new_pm
            cur_edges = _active_undirected(new_pm)
            state["down_links"] = [{"src": a, "dst": b, "bw": INFO[(a, b)][0], "delay": INFO[(a, b)][1]}
                                   for (a, b) in BASE_LINKS if (a, b) not in cur_edges]
            cur, now = read_ports(), time.time()
        except Exception as e:
            print("monitor:", e)
            continue

        dt = now - pt
        for (d, p), nb in state["pm"].items():
            if (d, p) in cur and (d, p) in prev and (d, nb) in INFO:
                bw, delay = INFO[(d, nb)]
                db = cur[(d, p)][0] - prev[(d, p)][0]
                dpk = cur[(d, p)][1] - prev[(d, p)][1]
                ddr = cur[(d, p)][2] - prev[(d, p)][2]
                mbps = db * 8 / dt / 1e6
                util = min(max(mbps / bw, 0.0), 1.2)
                hist[(d, nb)].append((util, dpk, ddr))
                if RECORD_DATASET:
                    LOGW.writerow([round(now, 2), d, nb, bw, delay, round(mbps, 8),
                                    round(mbps / bw, 8), dpk, ddr])
                    LOG.flush()

        prev, pt = cur, now
        predict()

        topo_changed = (cur_edges != prev_edges)
        prev_edges = cur_edges
        if topo_changed and not state["installing"]:
            print(f"[{time.strftime('%H:%M:%S')}] Cambio fisico de enlaces detectado (caidos={len(state['down_links'])}); recalculando rutas...")
            threading.Thread(target=install, args=(state["algo"],), daemon=True).start()
        elif state["algo"] == "ml" and not state["installing"] \
           and now - state["last_install"] > ML_REFRESH:
            threading.Thread(target=install, args=("ml",), daemon=True).start()


# ---------- API para la GUI ----------
@app.get("/api/topology")
def topology():
    switches = sorted(session.get(f"{RYU}/stats/switches", timeout=5).json())
    links, seen = [], set()
    for (d, p), nb in state["pm"].items():
        key = tuple(sorted((d, nb)))
        if key in seen:
            continue
        seen.add(key)
        a, b = key
        bw, delay = INFO[key]
        links.append({
            "src": a, "dst": b, "bw": bw, "delay": delay, "status": "up",
            "util": round(max(state["util"].get((a, b), 0), state["util"].get((b, a), 0)), 3),
            "pred": round(max(state["pred"].get((a, b), 0), state["pred"].get((b, a), 0)), 3),
        })
    hosts = [{"id": f"h{i}", "ip": f"10.0.0.{i}", "switch": i} for i in switches]
    return jsonify({
        "controller": CONTROLLER,
        "switches": switches,
        "hosts": hosts,
        "links": links,
        "down_links": state["down_links"],
        "algo": state["algo"]
    })


@app.get("/api/agent-activity")
def agent_activity():
    hermes_up = False
    try:
        out = subprocess.check_output(["pgrep", "-f", "hermes_cli.main"], timeout=1.5).decode().strip()
        hermes_up = bool(out)
    except Exception:
        hermes_up = False
    return jsonify({
        "hermes_online": hermes_up,
        "down_links_count": len(state["down_links"]),
        "down_links": state["down_links"],
        "audit_events": _tail_jsonl("audit.jsonl", 8),
        "monitor_events": _tail_jsonl("monitor.jsonl", 8),
    })


@app.get("/api/path")
def path():
    s, d = int(request.args["src"]), int(request.args["dst"])
    return jsonify({"src": s, "dst": d, "algo": state["algo"],
                    "path": state["paths"].get((s, d), [])})


@app.post("/api/algorithm")
def set_algorithm():
    algo = request.get_json(force=True).get("algo")
    if algo not in ("hops", "bw", "ml"):
        return jsonify({"error": "algo debe ser hops, bw o ml"}), 400
    changed = install(algo)
    return jsonify({"algo": algo, "changed": changed})


@app.get("/api/metrics")
def model_metrics():
    return jsonify(json.load(open("metrics.json")))


@app.get("/")
def index():
    return send_from_directory("static", "index.html")



@app.route("/api/ping")
def api_ping():
    import subprocess, json
    src = int(request.args.get("src", 1))
    dst = int(request.args.get("dst", 14))
    res = subprocess.run(
        ["python3", "/home/juanss/NetOps_AI/tools/connectivity_tools.py", "--mode", "ping", "--src", str(src), "--dst", str(dst)],
        capture_output=True, text=True, timeout=15
    )
    try:
        data = json.loads(res.stdout)
        dp = data.get("dataplane_ping") or {}
        ok = bool(dp.get("ping_ok") if dp.get("executed") else data.get("connectivity_ok"))
        fwd = " → ".join(data.get("forward_path", []))
        rev = " → ".join(data.get("reverse_path", []))
        return jsonify({
            "ok": ok, "src": src, "dst": dst,
            "rtt_ms": dp.get("avg_rtt_ms"),
            "dataplane": bool(dp.get("executed")),
            "detail": f"Ida: {fwd} | Vuelta: {rev}" if fwd else ""
        })
    except Exception as e:
        return jsonify({"ok": False, "src": src, "dst": dst, "detail": str(e)})

@app.route("/api/recalculate", methods=["POST"])
def api_recalculate():
    with lock:
        state["last_install"] = 0
    return jsonify({"ok": True, "algo": state["algo"]})

if __name__ == "__main__":
    state["pm"] = port_map()
    clear_flows(range(1, N + 1))
    install("hops", full=True)
    threading.Thread(target=monitor, daemon=True).start()
    app.run(host="0.0.0.0", port=5000, threaded=True)
