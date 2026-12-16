#!/bin/bash
python3 - <<'PY'
import subprocess, sys
sys.path.insert(0, "/home/mininet/tests")
from _nsfnet_map import LINKS, build_pair_ports

down_nodes = []
for i in range(1, 15):
    ctrl = subprocess.check_output(["sudo", "ovs-vsctl", "get-controller", f"s{i}"], text=True).strip()
    if not ctrl:
        down_nodes.append(f"s{i}")

pp = build_pair_ports()
down_links = []
for a, b in LINKS:
    if_a, if_b = pp[(a, b)]
    st_a = subprocess.check_output(["cat", f"/sys/class/net/{if_a}/operstate"], text=True).strip()
    st_b = subprocess.check_output(["cat", f"/sys/class/net/{if_b}/operstate"], text=True).strip()
    if st_a != "up" or st_b != "up":
        down_links.append(f"s{a} <-> s{b}")

ps_out = subprocess.check_output(["ps", "-eo", "args"], text=True)
clients = [line for line in ps_out.splitlines() if "iperf" in line and " -c " in line]
servers = [line for line in ps_out.splitlines() if "iperf" in line and " -s" in line]

if clients:
    traf_msg = f"ACTIVO ({len(clients)} flujo(s) cliente enviando datos)"
elif servers:
    traf_msg = f"En espera ({len(servers)} servidor(es) escuchando, 0 flujos activos)"
else:
    traf_msg = "Detenido (0 procesos)"

print("=== ESTADO ACTUAL DE SIMULACIONES EN MININET ===")
print("Nodos caidos  :", ", ".join(down_nodes) if down_nodes else "Ninguno (14/14 activos)")
print("Enlaces caidos:", ", ".join(down_links) if down_links else "Ninguno (21/21 activos)")
print("Trafico iperf :", traf_msg)
PY
