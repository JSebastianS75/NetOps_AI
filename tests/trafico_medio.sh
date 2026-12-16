#!/bin/bash
set -e
PID_H1=$(pgrep -f "mininet:h1$" | head -1)
PID_H4=$(pgrep -f "mininet:h4$" | head -1)
PID_H11=$(pgrep -f "mininet:h11$" | head -1)
PID_H14=$(pgrep -f "mininet:h14$" | head -1)
[ -z "$PID_H1" ] && echo "ERROR: Mininet no esta activo." && exit 1

sudo pkill -x iperf 2>/dev/null || true
sudo mnexec -a "$PID_H14" iperf -s -u -p 7101 >/dev/null 2>&1 &
sudo mnexec -a "$PID_H11" iperf -s -u -p 7102 >/dev/null 2>&1 &
sleep 1

sudo mnexec -a "$PID_H1" iperf -c 10.0.0.14 -u -b 2.8M -p 7101 -t 600 >/dev/null 2>&1 &
sudo mnexec -a "$PID_H4" iperf -c 10.0.0.11 -u -b 2.6M -p 7102 -t 600 >/dev/null 2>&1 &
echo "OK: Trafico MEDIO activo (~55% en rutas s3-s6-s14 y s4-s11)."
