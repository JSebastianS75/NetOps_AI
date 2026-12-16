#!/bin/bash
set -e
SW=${1:?Uso: bash ~/tests/activar_nodo.sh <sw> (ej: 7)}
if ! [[ "$SW" =~ ^[0-9]+$ ]] || [ "$SW" -lt 1 ] || [ "$SW" -gt 14 ]; then
  echo "ERROR: Indica un switch entre 1 y 14." && exit 1
fi
for iface in $(sudo ovs-vsctl list-ports "s${SW}"); do
  sudo ip link set "$iface" up
done
sudo ovs-vsctl set-controller "s${SW}" tcp:192.168.56.103:6653
echo "OK: Nodo s${SW} ACTIVADO."
