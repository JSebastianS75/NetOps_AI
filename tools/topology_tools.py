#!/usr/bin/env python3
"""Herramienta 2: Consulta de topología, algoritmo activo y predicciones en Flask."""
import argparse, json, os, urllib.request
from datetime import datetime, timezone

FLASK_URL = os.getenv("FLASK_API_URL", "http://127.0.0.1:5000").rstrip("/")
TIMEOUT = float(os.getenv("NETOPS_TIMEOUT", "6.0"))

def get_network_topology(flask_url: str = FLASK_URL, timeout: float = TIMEOUT) -> dict:
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        with urllib.request.urlopen(f"{flask_url}/api/topology", timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8"))
    except Exception as exc:
        return {"tool": "get_network_topology", "timestamp": ts, "status": "unreachable", "error": str(exc)}

    links = data.get("links", [])
    down_links = data.get("down_links", [])
    down_switches = data.get("down_switches", [])
    top_links = sorted(links, key=lambda l: (l.get("util", 0), l.get("pred", 0)), reverse=True)[:5]
    return {
        "tool": "get_network_topology",
        "timestamp": ts,
        "source": f"{flask_url}/api/topology",
        "status": "ok",
        "active_algorithm": data.get("algo"),
        "controller": data.get("controller"),
        "switch_count": len(data.get("switches", [])),
        "down_switches": [f"s{x}" for x in down_switches],
        "host_count": len(data.get("hosts", [])),
        "link_count": len(links),
        "down_links": [f"s{l['src']}-s{l['dst']}" for l in down_links],
        "top_loaded_links": top_links,
        "links": links,
    }

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--pretty", action="store_true")
    args = p.parse_args()
    print(json.dumps(get_network_topology(), indent=2 if args.pretty else None, ensure_ascii=False))
