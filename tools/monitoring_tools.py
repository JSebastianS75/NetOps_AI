#!/usr/bin/env python3
"""Herramienta 3: Estadísticas de enlaces, descartes y detección de anomalías."""
import argparse, json, os, urllib.request
from datetime import datetime, timezone
from controller_tools import get_controller_status, RYU_URL
from topology_tools import get_network_topology, FLASK_URL

UTIL_WARN = float(os.getenv("UTIL_WARN_THRESHOLD", "0.70"))

def get_network_metrics(util_threshold: float = UTIL_WARN) -> dict:
    ts = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
    ctrl = get_controller_status()
    topo = get_network_topology()
    alerts = []

    down_sw = topo.get("down_switches") or [f"s{d}" for d in ctrl.get("missing_dpids", [])]
    down_lk = topo.get("down_links") or []

    if down_sw:
        alerts.append(f"Nodo(s) caído(s): {', '.join(down_sw)} (switches activos: {ctrl['switch_count']}/14)")
    if down_lk:
        alerts.append(f"Enlace(s) caído(s): {', '.join(down_lk)}")
    if ctrl["status"] == "unreachable":
        alerts.append(f"Controlador Ryu inaccesible en {RYU_URL}")
    elif ctrl["status"] != "healthy" and not down_sw and not down_lk:
        alerts.append(f"Controlador Ryu en estado {ctrl['status']} (enlaces dirigidos LLDP: {ctrl['lldp_directed_links']}/42)")
    if topo.get("status") != "ok":
        alerts.append(f"Backend Flask inaccesible en {FLASK_URL}")

    congested = []
    predicted_high = []
    for lk in topo.get("links", []):
        u = float(lk.get("util", 0.0))
        pr = float(lk.get("pred", 0.0))
        label = f"s{lk['src']}-s{lk['dst']}"
        if u >= util_threshold:
            congested.append({"link": label, "util": u, "pred": pr, "bw_mbps": lk["bw"], "delay_ms": lk["delay"]})
            alerts.append(f"Congestión activa en {label}: util={round(u*100,1)}% (>= {round(util_threshold*100)}%)")
        elif pr >= util_threshold:
            predicted_high.append({"link": label, "util": u, "pred": pr, "bw_mbps": lk["bw"], "delay_ms": lk["delay"]})
            alerts.append(f"Congestión predicha por ML en {label}: pred={round(pr*100,1)}%")

    drops_total = 0
    port_errors = []
    if ctrl["status"] != "unreachable":
        for dpid in ctrl["dpids"]:
            try:
                with urllib.request.urlopen(f"{RYU_URL}/stats/port/{dpid}", timeout=2.0) as r:
                    pdata = json.loads(r.read().decode("utf-8")).get(str(dpid), [])
                for p in pdata:
                    if isinstance(p.get("port_no"), int):
                        drops_total += int(p.get("rx_dropped", 0)) + int(p.get("tx_dropped", 0))
            except Exception as exc:
                port_errors.append(f"s{dpid}: {exc}")

    return {
        "tool": "get_network_metrics",
        "timestamp": ts,
        "sources": [RYU_URL, FLASK_URL],
        "overall_health": "anomaly_detected" if alerts else "normal",
        "active_algorithm": topo.get("active_algorithm"),
        "controller_status": ctrl["status"],
        "switches_online": ctrl["switch_count"],
        "down_switches": down_sw,
        "links_discovered": topo.get("link_count", 0),
        "down_links": down_lk,
        "util_threshold": util_threshold,
        "congested_links": congested,
        "predicted_congested_links": predicted_high,
        "total_port_drops": drops_total,
        "alerts": alerts,
        "port_errors": port_errors,
    }

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--threshold", type=float, default=UTIL_WARN)
    p.add_argument("--pretty", action="store_true")
    args = p.parse_args()
    print(json.dumps(get_network_metrics(args.threshold), indent=2 if args.pretty else None, ensure_ascii=False))
