#!/bin/bash
set -e
A=${1:?Uso: bash ~/tests/desactivar_enlace.sh <sw1> <sw2> (ej: 1 3)}
B=${2:?Uso: bash ~/tests/desactivar_enlace.sh <sw1> <sw2> (ej: 1 3)}
python3 - "$A" "$B" <<'PY'
import subprocess, sys
sys.path.insert(0, "/home/mininet/tests")
from _nsfnet_map import build_pair_ports

a, b = int(sys.argv[1]), int(sys.argv[2])
pp = build_pair_ports()
if (a, b) not in pp:
    print(f"ERROR: No existe enlace directo entre s{a} y s{b}.")
    sys.exit(1)
for iface in pp[(a, b)]:
    subprocess.run(["sudo", "ip", "link", "set", iface, "down"], check=True)
print(f"OK: Enlace s{a} <-> s{b} DESACTIVADO.")
PY
