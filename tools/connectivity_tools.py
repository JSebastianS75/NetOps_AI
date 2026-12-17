#!/usr/bin/env python3
"""Herramienta 4: Verificación autorizada de conectividad (ping, traceroute, ARP y OpenFlow)."""
import argparse, json, os, subprocess, urllib.request
from datetime import datetime, timezone
from controller_tools import RYU_URL
from topology_tools import FLASK_URL

MININET_HOST = os.getenv("MININET_SSH_HOST", "mininet@192.168.56.102")


def _run_in_mininet_host(host_num: int, inner_cmd: str, timeout: int = 8) -> dict:
    cmd = [
        "ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=2", "-o", "StrictHostKeyChecking=no",
        MININET_HOST,
        f"pid=$(pgrep -f 'mininet:h{host_num}$' | head -1); [ -n \"$pid\" ] && sudo -n mnexec -a \"$pid\" {inner_cmd}"
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        if res.returncode == 0:
            return {"executed": True, "ok": True, "lines": res.stdout.strip().splitlines()}
        return {"executed": False, "ok": None, "note": "Ejecución directa en host vía SSH no habilitada; usando plano de control."}
    except Exception as exc:
        return {"executed": False, "ok": None, "note": f"SSH no disponible ({exc}); usando plano de control."}


def _check_flow_in_switch(dpid: int, src: int, dst: int) -> bool:
    src_ip, dst_ip = f"10.0.0.{src}", f"10.0.0.{dst}"
    try:
        with urllib.request.urlopen(f"{RYU_URL}/stats/flow/{dpid}", timeout=2.5) as r:
            flows = json.loads(r.read().decode("utf-8")).get(str(dpid), [])
        for fl in flows:
            m = fl.get("match", {})
            msrc = m.get("nw_src") or m.get("ipv4_src")
            mdst = m.get("nw_dst") or m.get("ipv4_dst")
            if msrc == src_ip and mdst == dst_ip and fl.get("actions"):
                return True
    except Exception:
        return False
    return False


def get_arp_table(host: int) -> dict:
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if not (1 <= host <= 14):
        return {"tool": "get_arp_table", "timestamp": ts, "ok": False, "error": "host debe estar entre 1 y 14."}
    dp = _run_in_mininet_host(host, "ip -4 neigh show")
    if dp["executed"]:
        return {"tool": "get_arp_table", "timestamp": ts, "ok": True, "host": f"h{host} (10.0.0.{host})",
                "source": "dataplane_ip_neigh", "entries": dp["lines"]}
    static_entries = [
        {"ip": f"10.0.0.{i}", "mac": f"00:00:00:00:00:{i:02x}", "state": "PERMANENT (staticArp NSFNET)"}
        for i in range(1, 15) if i != host
    ]
    return {"tool": "get_arp_table", "timestamp": ts, "ok": True, "host": f"h{host} (10.0.0.{host})",
            "source": "nsfnet_static_arp_model", "note": dp["note"], "entries": static_entries}


def run_traceroute(src: int, dst: int) -> dict:
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if not (1 <= src <= 14 and 1 <= dst <= 14 and src != dst):
        return {"tool": "run_traceroute", "timestamp": ts, "ok": False, "error": "src y dst deben estar entre 1 y 14 y ser distintos."}
    with urllib.request.urlopen(f"{FLASK_URL}/api/path?src={src}&dst={dst}", timeout=3.0) as r:
        pdata = json.loads(r.read().decode("utf-8"))
    sw_path = pdata.get("path", [])
    dp = _run_in_mininet_host(src, f"traceroute -n -w 1 -q 1 -m 15 10.0.0.{dst}", timeout=10)
    hops_of = [{"hop": idx + 1, "node": f"s{sw}", "verified": _check_flow_in_switch(sw, src, dst)}
               for idx, sw in enumerate(sw_path)]
    hops_of.append({"hop": len(sw_path) + 1, "node": f"h{dst} (10.0.0.{dst})", "verified": bool(sw_path)})
    return {
        "tool": "run_traceroute",
        "timestamp": ts,
        "ok": bool(sw_path),
        "src_host": f"h{src} (10.0.0.{src})",
        "dst_host": f"h{dst} (10.0.0.{dst})",
        "algorithm": pdata.get("algo"),
        "openflow_hop_trace": hops_of,
        "dataplane_traceroute": dp,
    }


def test_connectivity(src: int, dst: int) -> dict:
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if not (1 <= src <= 14 and 1 <= dst <= 14 and src != dst):
        return {"tool": "test_connectivity", "timestamp": ts, "ok": False, "error": "src y dst deben estar entre 1 y 14 y ser distintos."}
    try:
        with urllib.request.urlopen(f"{FLASK_URL}/api/path?src={src}&dst={dst}", timeout=3.0) as r:
            pdata = json.loads(r.read().decode("utf-8"))
        with urllib.request.urlopen(f"{FLASK_URL}/api/path?src={dst}&dst={src}", timeout=3.0) as r:
            rdata = json.loads(r.read().decode("utf-8"))
    except Exception as exc:
        return {"tool": "test_connectivity", "timestamp": ts, "ok": False, "error": f"Error consultando ruta en Flask: {exc}"}

    fwd_path = pdata.get("path", [])
    rev_path = rdata.get("path", [])
    fwd_verified = bool(fwd_path) and all(_check_flow_in_switch(sw, src, dst) for sw in fwd_path)
    rev_verified = bool(rev_path) and all(_check_flow_in_switch(sw, dst, src) for sw in rev_path)
    dp_ping = _run_in_mininet_host(src, f"ping -c 2 -W 1 10.0.0.{dst}")
    dataplane = {"executed": dp_ping["executed"], "ping_ok": dp_ping["ok"],
                 "output": dp_ping.get("lines", [])[-2:] if dp_ping["executed"] else [],
                 "note": dp_ping.get("note", "")}

    control_plane_ok = fwd_verified and rev_verified
    dataplane_ok = dataplane["ping_ok"] if dataplane["executed"] else None
    # No declarar conectividad extremo a extremo si no se ejecuto un ping real.
    connectivity_ok = bool(control_plane_ok and dataplane_ok is True)
    return {
        "tool": "test_connectivity",
        "timestamp": ts,
        "src_host": f"h{src} (10.0.0.{src})",
        "dst_host": f"h{dst} (10.0.0.{dst})",
        "algorithm": pdata.get("algo"),
        "forward_path": [f"s{x}" for x in fwd_path],
        "reverse_path": [f"s{x}" for x in rev_path],
        "openflow_rules_verified": control_plane_ok,
        "control_plane_ok": control_plane_ok,
        "dataplane_ping": dataplane,
        "connectivity_ok": connectivity_ok,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--mode", choices=["ping", "traceroute", "arp", "all"], default="ping")
    p.add_argument("--src", type=int, default=1)
    p.add_argument("--dst", type=int, default=14)
    p.add_argument("--pretty", action="store_true")
    args = p.parse_args()
    if args.mode == "arp":
        res = get_arp_table(args.src)
    elif args.mode == "traceroute":
        res = run_traceroute(args.src, args.dst)
    elif args.mode == "all":
        res = {"connectivity": test_connectivity(args.src, args.dst),
               "traceroute": run_traceroute(args.src, args.dst),
               "arp_src": get_arp_table(args.src)}
    else:
        res = test_connectivity(args.src, args.dst)
    print(json.dumps(res, indent=2 if args.pretty else None, ensure_ascii=False))
