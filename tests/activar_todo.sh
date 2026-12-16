#!/usr/bin/env bash
sudo pkill -9 -f iperf 2>/dev/null || true
echo "[+] Restaurando todos los switches OVS y enlaces NSFNET..."
for i in $(seq 1 14); do
  sudo ovs-vsctl set-controller s${i} tcp:192.168.56.103:6653 2>/dev/null || true
  sudo ip link set s${i} up 2>/dev/null || true
done
for iface in $(ip -o link show | awk -F': ' '{print $2}' | cut -d'@' -f1 | grep -E '^s[0-9]+-eth[0-9]+$'); do
  sudo ip link set "$iface" up 2>/dev/null || true
done
echo "[OK] Todos los switches y enlaces levantados. Espera ~4s para convergencia LLDP."
