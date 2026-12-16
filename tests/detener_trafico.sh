#!/bin/bash
sudo pkill -x iperf 2>/dev/null || true
echo "OK: Todo el trafico de prueba (iperf) detenido."
