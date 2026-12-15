#!/usr/bin/env python3
"""Herramientas 5, 6 y 7: Consulta de ruta, propuesta alternativa, cambio con aprobación y auditoría."""
import argparse, heapq, json, os, urllib.request
from datetime import datetime, timezone
from topology_tools import get_network_topology, FLASK_URL
from connectivity_tools import test_connectivity

AUDIT_LOG = os.getenv("NETOPS_AUDIT_LOG", os.path.expanduser("~/NetOps_AI/logs/audit.jsonl"))

def _log_audit(entry: dict) -> None:
    os.makedirs(os.path.dirname(AUDIT_LOG), exist_ok=True)
    with open(AUDIT_LOG, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")

def _dijkstra(links: list, src: int, dst: int, mode: str):
    adj = {i: [] for i in range(1, 15)}
    edge_info = {}
    for lk in links:
        a, b = int(lk["src"]), int(lk["dst"])
        bw, delay = float(lk["bw"]), float(lk["delay"])
        util, pred = float(lk.get("util", 0.0)), float(lk.get("pred", 0.0))
        if mode == "hops":
            w = 1.0
        elif mode == "bw":
            w = 100.0 / bw
        else:  # ml
            p = min(max(pred, util), 0.95)
            w = delay / (1.0 - p)
        adj[a].append((b, w))
        adj[b].append((a, w))
        edge_info[(a, b)] = edge_info[(b, a)] = lk

    pq = [(0.0, src, [src])]
    seen = set()
    while pq:
        cost, u, path = heapq.heappop(pq)
        if u == dst:
            hops = len(path) - 1
            total_delay = sum(edge_info[(path[i], path[i+1])]["delay"] for i in range(hops))
            min_bw = min(edge_info[(path[i], path[i+1])]["bw"] for i in range(hops)) if hops else 0
            max_util = max(edge_info[(path[i], path[i+1])]["util"] for i in range(hops)) if hops else 0
            max_pred = max(edge_info[(path[i], path[i+1])]["pred"] for i in range(hops)) if hops else 0
            return {
                "path": path,
                "path_str": " -> ".join(f"s{x}" for x in path),
                "hops": hops,
                "total_delay_ms": total_delay,
                "bottleneck_bw_mbps": min_bw,
                "max_util": round(max_util, 3),
                "max_pred": round(max_pred, 3),
                "cost": round(cost, 2),
            }
        if u in seen:
            continue
        seen.add(u)
        for v, w in adj[u]:
            if v not in seen:
                heapq.heappush(pq, (cost + w, v, path + [v]))
    return None

def get_current_path(src: int, dst: int) -> dict:
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        with urllib.request.urlopen(f"{FLASK_URL}/api/path?src={src}&dst={dst}", timeout=3.0) as r:
            data = json.loads(r.read().decode("utf-8"))
        path = data.get("path", [])
        return {
            "tool": "get_current_path",
            "timestamp": ts,
            "src": f"h{src}",
            "dst": f"h{dst}",
            "active_algorithm": data.get("algo"),
            "path": path,
            "path_str": " -> ".join(f"s{x}" for x in path),
        }
    except Exception as exc:
        return {"tool": "get_current_path", "timestamp": ts, "error": str(exc)}

def propose_alternative_path(src: int, dst: int, reason: str = "Optimización o mitigación de congestión") -> dict:
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    topo = get_network_topology()
    if topo.get("status") != "ok":
        return {"tool": "propose_alternative_path", "timestamp": ts, "error": "Topología no disponible en Flask"}

    links = topo["links"]
    cur_algo = topo["active_algorithm"]
    candidates = {m: _dijkstra(links, src, dst, m) for m in ("hops", "bw", "ml")}
    current = candidates.get(cur_algo)

    # Elegir mejor algoritmo alternativo (prioriza 'ml' si evita congestión o reduce retardo ponderado)
    best_algo = "ml" if cur_algo != "ml" else "bw"
    for m in ("ml", "bw", "hops"):
        if m != cur_algo and candidates[m]:
            if candidates[m]["max_util"] < current["max_util"] or candidates[m]["path"] != current["path"]:
                best_algo = m
                break

    proposed = candidates[best_algo]
    result = {
        "tool": "propose_alternative_path",
        "timestamp": ts,
        "network_modified": False,
        "requires_explicit_approval": True,
        "problem_or_trigger": reason,
        "pair": f"h{src} -> h{dst}",
        "current": {"algorithm": cur_algo, **current},
        "proposal": {"recommended_algorithm": best_algo, **proposed},
        "all_evaluated": candidates,
        "risks_and_notes": "El cambio actualiza las reglas OpenFlow en los switches afectados; no altera rutas que mantengan el mismo camino.",
        "next_step": f"Solicitar confirmación explícita del administrador para ejecutar apply_reroute --algo {best_algo}",
    }
    _log_audit({"event": "proposal_generated", "timestamp": ts, "pair": f"h{src}->h{dst}", "reason": reason, "recommended_algo": best_algo})
    return result

def apply_reroute(algo: str, approved: bool, approver: str = "admin", reason: str = "Aprobado por operador", verify_src: int = 1, verify_dst: int = 14) -> dict:
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if algo not in ("hops", "bw", "ml"):
        return {"tool": "apply_reroute", "timestamp": ts, "executed": False, "error": "Algoritmo inválido (use hops, bw o ml)."}

    if not approved:
        res = {
            "tool": "apply_reroute",
            "timestamp": ts,
            "executed": False,
            "status": "blocked_pending_approval",
            "message": "Operación bloqueada: se requiere aprobación explícita (--approved) del administrador antes de modificar rutas.",
        }
        _log_audit({"event": "execution_blocked_no_approval", "timestamp": ts, "requested_algo": algo, "approver": approver, "reason": reason})
        return res

    before = get_current_path(verify_src, verify_dst)
    try:
        payload = json.dumps({"algo": algo}).encode("utf-8")
        req = urllib.request.Request(f"{FLASK_URL}/api/algorithm", data=payload, headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=5.0) as r:
            api_resp = json.loads(r.read().decode("utf-8"))
    except Exception as exc:
        err_res = {"tool": "apply_reroute", "timestamp": ts, "executed": False, "error": f"Fallo al aplicar algoritmo en Flask: {exc}"}
        _log_audit({"event": "execution_failed", "timestamp": ts, "algo": algo, "approver": approver, "error": str(exc)})
        return err_res

    verification = test_connectivity(verify_src, verify_dst)
    result = {
        "tool": "apply_reroute",
        "timestamp": ts,
        "executed": True,
        "approved_by": approver,
        "reason": reason,
        "backend_response": api_resp,
        "before_path": before.get("path_str"),
        "after_path": " -> ".join(verification.get("forward_path", [])),
        "verification": {
            "openflow_rules_verified": verification.get("openflow_rules_verified"),
            "connectivity_ok": verification.get("connectivity_ok"),
            "dataplane_ping": verification.get("dataplane_ping"),
        },
        "audit_log": AUDIT_LOG,
    }
    _log_audit({"event": "reroute_applied_and_verified", **result})
    return result

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)

    p_cur = sub.add_parser("current")
    p_cur.add_argument("--src", type=int, default=1)
    p_cur.add_argument("--dst", type=int, default=14)

    p_prop = sub.add_parser("propose")
    p_prop.add_argument("--src", type=int, default=1)
    p_prop.add_argument("--dst", type=int, default=14)
    p_prop.add_argument("--reason", default="Evaluación de ruta alternativa")

    p_app = sub.add_parser("apply")
    p_app.add_argument("--algo", required=True, choices=["hops", "bw", "ml"])
    p_app.add_argument("--approved", action="store_true")
    p_app.add_argument("--approver", default="admin")
    p_app.add_argument("--reason", default="Autorizado por administrador")
    p_app.add_argument("--src", type=int, default=1)
    p_app.add_argument("--dst", type=int, default=14)

    p.add_argument("--pretty", action="store_true")
    args = p.parse_args()

    if args.cmd == "current":
        out = get_current_path(args.src, args.dst)
    elif args.cmd == "propose":
        out = propose_alternative_path(args.src, args.dst, args.reason)
    else:
        out = apply_reroute(args.algo, args.approved, args.approver, args.reason, args.src, args.dst)
    print(json.dumps(out, indent=2 if args.pretty else None, ensure_ascii=False))
