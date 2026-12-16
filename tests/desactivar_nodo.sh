#!/bin/bash
set -e
SW=${1:?Uso: bash ~/tests/desactivar_nodo.sh <sw> (ej: 7)}
if ! [[ "$SW" =~ ^[0-9]+$ ]] || [ "$SW" -lt 1 ] || [ "$SW" -gt 14 ]; then
  echo "ERROR: Indica un switch entre 1 y 14." && exit 1
fi
sudo ovs-vsctl del-controller "s${SW}"
for iface in $(sudo ovs-vsctl list-ports "s${SW}"); do
  sudo ip link set "$iface" down
done
echo "OK: Nodo s${SW} DESACTIVADO."
