#!/bin/bash
set -e
PID_H1=$(pgrep -f "mininet:h1$" | head -1)
PID_H6=$(pgrep -f "mininet:h6$" | head -1)
PID_H14=$(pgrep -f "mininet:h14$" | head -1)
[ -z "$PID_H1" ] && echo "ERROR: Mininet no esta activo." && exit 1

sudo pkill -x iperf 2>/dev/null || true
sudo mnexec -a "$PID_H14" iperf -s -u -p 7201 >/dev/null 2>&1 &
sudo mnexec -a "$PID_H6" iperf -s -u -p 7202 >/dev/null 2>&1 &
sleep 1

sudo mnexec -a "$PID_H1" iperf -c 10.0.0.14 -u -b 4.8M -p 7201 -t 600 >/dev/null 2>&1 &
sudo mnexec -a "$PID_H1" iperf -c 10.0.0.6 -u -b 4.5M -p 7202 -t 600 >/dev/null 2>&1 &
echo "OK: Trafico ALTO (saturacion >85% en s1-s3, s3-s6 y s6-s14) activo."
