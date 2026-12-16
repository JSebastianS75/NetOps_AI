import csv, json, os, subprocess, threading, time
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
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
         "switches": list(range(1, N + 1)), "last_install": 0,
         "installing": False, "recalc_pending": False, "down_links": []}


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


def _port_is_up(dpid: int) -> set:
    try:
        data = session.get(f"{RYU}/stats/portdesc/{dpid}", timeout=2.5).json()
        up = set()
        for p in data.get(str(dpid), []):
            pno = p.get("port_no")
            if isinstance(pno, int):
                if (int(p.get("config", 0)) & 1) == 0 and (int(p.get("state", 0)) & 1) == 0:
                    up.add(pno)
        return up
    except Exception:
        return set()


_phys_lock = threading.Lock()
_phys_cache = {"ts": 0.0, "res": None}


def _refresh_physical_state(force: bool = False):
    with _phys_lock:
        now = time.time()
        if not force and _phys_cache["res"] is not None and (now - _phys_cache["ts"]) < 1.0:
            return _phys_cache["res"]
    try:
        sw_now = sorted(int(x) for x in session.get(f"{RYU}/stats/switches", timeout=3).json())
    except Exception:
        sw_now = state.get("switches", sorted({d for (d, _) in state["pm"].keys()}))
    alive_set = set(sw_now)
    up_ports = {}
    if sw_now:
        with ThreadPoolExecutor(max_workers=min(14, len(sw_now))) as pool:
            for dpid, ports in zip(sw_now, pool.map(_port_is_up, sw_now)):
                up_ports[dpid] = ports
    try:
        raw_pm = port_map()
    except Exception:
        raw_pm = dict(state["pm"])
    rev = {(d, nb): p for (d, p), nb in raw_pm.items()}
    live_pm = {}
    for (d, p), nb in raw_pm.items():
        if d in alive_set and nb in alive_set and p in up_ports.get(d, set()):
            p_nb = rev.get((nb, d))
            if p_nb is not None and p_nb in up_ports.get(nb, set()):
                live_pm[(d, p)] = nb
    cur_edges = _active_undirected(live_pm)
    down_links = [
        {"src": a, "dst": b, "bw": INFO[(a, b)][0], "delay": INFO[(a, b)][1]}
        for (a, b) in BASE_LINKS
        if (a, b) not in cur_edges or a not in alive_set or b not in alive_set
    ]
    state["switches"] = sw_now
    state["pm"] = live_pm
    state["down_links"] = down_links
    _phys_cache["ts"] = time.time()
    _phys_cache["res"] = (sw_now, live_pm, cur_edges)
    return sw_now, live_pm, cur_edges


def _purge_broken_paths(alive_set: set, cur_edges: set):
    broken = [
        pair for pair, p in state["paths"].items()
        if any(sw not in alive_set for sw in p)
        or any(tuple(sorted((p[i], p[i + 1]))) not in cur_edges for i in range(len(p) - 1))
    ]
    for pair in broken:
        state["paths"].pop(pair, None)


def build_graph(algo):
    G = nx.DiGraph()
    alive = set(state.get("switches", range(1, N + 1)))
    for (d, p), nb in state["pm"].items():
        if d in alive and nb in alive:
            G.add_edge(d, nb, port=p, weight=weight(algo, d, nb))
    return G


def install(algo, full=False):
    with lock:
        state["installing"] = True
        state["recalc_pending"] = False
    installed = []
    failed = 0
    try:
        try:
            sw_now, _, cur_edges = _refresh_physical_state(force=True)
            with lock:
                _purge_broken_paths(set(sw_now), cur_edges)
        except Exception:
            pass

        plan = []
        with lock:
            G = build_graph(algo)
            for s, d in permutations(range(1, N + 1), 2):
                try:
                    path = nx.dijkstra_path(G, s, d, weight="weight")
                except (nx.NetworkXNoPath, nx.NodeNotFound):
                    state["paths"].pop((s, d), None)
                    continue
                if not full and state["paths"].get((s, d)) == path:
                    continue
                hops = [(sw, HOST_PORT if sw == d else G[sw][path[i + 1]]["port"]) for i, sw in enumerate(path)]
                plan.append((s, d, path, hops))

        def _program_pair(item):
            s, d, path, hops = item
            try:
                for sw, out in hops:
                    add_flow(sw, s, d, out)
                return (s, d, path, True)
            except Exception:
                return (s, d, path, False)

        if plan:
            with ThreadPoolExecutor(max_workers=12) as pool:
                for s, d, path, ok in pool.map(_program_pair, plan):
                    if ok:
                        installed.append((s, d, path))
                    else:
                        failed += 1
    finally:
        with lock:
            for s, d, path in installed:
                state["paths"][(s, d)] = path
            state["algo"] = algo
            state["last_install"] = time.time()
            state["installing"] = False
            pending = state["recalc_pending"] or (failed > 0)
            state["recalc_pending"] = False
        print(f"[{time.strftime('%H:%M:%S')}] algoritmo={algo} rutas_ok={len(installed)} fallidas={failed}")
        if pending:
            def _retry():
                time.sleep(0.8)
                install(state["algo"], full=True)
            threading.Thread(target=_retry, daemon=True).start()
    return len(installed)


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


_tg_lock = threading.Lock()
_tg_timer = None


def _trigger_telegram_check():
    global _tg_timer
    def _run():
        try:
            subprocess.run(["python3", "/home/juanss/NetOps_AI/scripts/monitor.py"],
                           timeout=25, check=False)
        except Exception:
            pass
    with _tg_lock:
        if _tg_timer is not None:
            _tg_timer.cancel()
        _tg_timer = threading.Timer(5.0, _run)
        _tg_timer.daemon = True
        _tg_timer.start()


def monitor():
    prev, pt = read_ports(), time.time()
    prev_sig = (_active_undirected(state["pm"]), tuple(state.get("switches", [])))
    while True:
        time.sleep(POLL)
        try:
            sw_now, _, cur_edges = _refresh_physical_state(force=True)
            with lock:
                _purge_broken_paths(set(sw_now), cur_edges)
        except Exception as e:
            print("monitor phys:", e)
            continue

        cur_sig = (cur_edges, tuple(sw_now))
        topo_changed = (cur_sig != prev_sig)
        prev_sig = cur_sig
        if topo_changed:
            if state["installing"]:
                state["recalc_pending"] = True
            else:
                print(f"[{time.strftime('%H:%M:%S')}] Cambio fisico detectado (enlaces_caidos={len(state['down_links'])}, switches={len(sw_now)}/14); recalculando OpenFlow (full=True)...")
                threading.Thread(target=install, args=(state["algo"], True), daemon=True).start()
            _trigger_telegram_check()

        try:
            cur, now = read_ports(), time.time()
        except Exception as e:
            print("monitor ports:", e)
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

        if not topo_changed and state["algo"] == "ml" and not state["installing"] \
           and now - state["last_install"] > ML_REFRESH:
            threading.Thread(target=install, args=("ml",), daemon=True).start()


# ---------- API para la GUI ----------
@app.get("/api/topology")
def topology():
    switches, live_pm, _ = _refresh_physical_state()
    alive_set = set(switches)
    down_switches = [i for i in range(1, N + 1) if i not in alive_set]
    links, seen = [], set()
    for (d, p), nb in live_pm.items():
        if d not in alive_set or nb not in alive_set:
            continue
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
        "down_switches": down_switches,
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


def _trace_openflow_path(src: int, dst: int) -> list:
    if src == dst:
        return []
    alive_set = set(state.get("switches", []))
    if src not in alive_set or dst not in alive_set:
        return []
    live_pm = dict(state.get("pm", {}))
    src_ip, dst_ip = f"10.0.0.{src}", f"10.0.0.{dst}"
    curr = src
    traced = [curr]
    visited = {curr}
    for _ in range(N + 1):
        try:
            flows = session.get(f"{RYU}/stats/flow/{curr}", timeout=2.0).json().get(str(curr), [])
        except Exception:
            return []
        best_port = None
        best_prio = -1
        for fl in flows:
            if int(fl.get("cookie", 0)) != 1:
                continue
            m = fl.get("match") or {}
            if m.get("nw_src") != src_ip or m.get("nw_dst") != dst_ip:
                continue
            prio = int(fl.get("priority", 0))
            if prio < best_prio:
                continue
            for act in fl.get("actions") or []:
                if isinstance(act, str) and act.startswith("OUTPUT:"):
                    try:
                        best_port = int(act.split(":", 1)[1])
                        best_prio = prio
                    except ValueError:
                        pass
                elif isinstance(act, dict) and act.get("type") == "OUTPUT":
                    best_port = int(act.get("port", -1))
                    best_prio = prio
        if best_port is None:
            return []
        if best_port == HOST_PORT:
            return traced if curr == dst else []
        nxt = live_pm.get((curr, best_port))
        if nxt is None or nxt not in alive_set or nxt in visited:
            return []
        traced.append(nxt)
        visited.add(nxt)
        curr = nxt
    return []


@app.get("/api/path")
def path():
    s, d = int(request.args["src"]), int(request.args["dst"])
    real_path = _trace_openflow_path(s, d)
    return jsonify({"src": s, "dst": d, "algo": state["algo"],
                    "path": real_path, "verified_openflow": bool(real_path)})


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
    changed = install(state["algo"], full=True)
    return jsonify({"ok": True, "algo": state["algo"], "changed": changed})

if __name__ == "__main__":
    _refresh_physical_state()
    clear_flows(range(1, N + 1))
    install("hops", full=True)
    threading.Thread(target=monitor, daemon=True).start()
    app.run(host="0.0.0.0", port=5000, threaded=True)
