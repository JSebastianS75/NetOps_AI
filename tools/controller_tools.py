#!/usr/bin/env python3
"""Herramienta 1: Consulta del estado del controlador Ryu (solo lectura)."""
import argparse, json, os, time, urllib.error, urllib.request
from datetime import datetime, timezone

RYU_URL = os.getenv("RYU_REST_URL", "http://192.168.56.103:8080").rstrip("/")
TIMEOUT = float(os.getenv("NETOPS_TIMEOUT", "3.0"))

def http_get_json(url: str, timeout: float = TIMEOUT):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method="GET"), timeout=timeout) as r:
            if r.status != 200:
                return False, None, f"HTTP {r.status} en {url}"
            return True, json.loads(r.read().decode("utf-8")), ""
    except Exception as exc:
        return False, None, f"{type(exc).__name__}: {exc}"

def get_controller_status(ryu_url: str = RYU_URL, timeout: float = TIMEOUT) -> dict:
    t0 = time.perf_counter()
    ok_sw, sw_data, err_sw = http_get_json(f"{ryu_url}/stats/switches", timeout)
    ok_ts, ts_data, err_ts = http_get_json(f"{ryu_url}/v1.0/topology/switches", timeout)
    ok_tl, tl_data, err_tl = http_get_json(f"{ryu_url}/v1.0/topology/links", timeout)
    latency_ms = round((time.perf_counter() - t0) * 1000, 2)

    dpids = sorted(int(x) for x in sw_data) if ok_sw and isinstance(sw_data, list) else []
    missing = sorted(set(range(1, 15)) - set(dpids))
    links_dir = len(tl_data) if ok_tl and isinstance(tl_data, list) else 0
    errors = [e for e in (err_sw, err_ts, err_tl) if e]

    if not ok_sw:
        status = "unreachable"
    elif len(dpids) == 14 and links_dir == 42:
        status = "healthy"
    else:
        status = "degraded"

    return {
        "tool": "get_controller_status",
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": ryu_url,
        "status": status,
        "latency_ms": latency_ms,
        "switch_count": len(dpids),
        "dpids": dpids,
        "missing_dpids": missing,
        "lldp_switches": len(ts_data) if ok_ts and isinstance(ts_data, list) else 0,
        "lldp_directed_links": links_dir,
        "errors": errors,
    }

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--pretty", action="store_true")
    args = p.parse_args()
    print(json.dumps(get_controller_status(), indent=2 if args.pretty else None, ensure_ascii=False))
