#!/usr/bin/env python3
"""
Plano de Datos: Topología NSFNET (14 Switches OVS, 21 Enlaces TCLink, 14 Hosts)
Énfasis 3: Aplicaciones y Servicios Telemáticos
"""

import random
import sys
import threading
import time
from subprocess import DEVNULL
from mininet.topo import Topo
from mininet.net import Mininet
from mininet.node import RemoteController, OVSSwitch
from mininet.link import TCLink
from mininet.cli import CLI
from mininet.log import setLogLevel, info

# IP de la VM donde se ejecuta Ryu
RYU_IP = '192.168.56.103'
RYU_PORT = 6653

# Matriz de Enlaces NSFNET: (Switch_A, Switch_B, Ancho_de_Banda_Mbps, Retardo_ms)
LINKS = [
    (1, 2, 10, 5),   (1, 3, 10, 8),   (1, 8, 5, 15),
    (2, 3, 10, 4),   (2, 4, 8, 10),   (3, 6, 5, 12),
    (4, 5, 10, 6),   (4, 11, 5, 20),  (5, 6, 8, 7),
    (5, 7, 10, 9),   (6, 10, 5, 14),  (6, 14, 5, 18),
    (7, 8, 10, 5),   (8, 9, 10, 6),   (9, 10, 8, 8),
    (9, 12, 5, 11),  (9, 13, 5, 13),  (11, 12, 10, 7),
    (11, 13, 8, 9),  (12, 14, 10, 6), (13, 14, 10, 5),
]

class NSFNet(Topo):
    def build(self):
        sw = {}
        # 1. Crear 14 Switches OVS con OpenFlow 1.3 y 14 Hosts
        for i in range(1, 15):
            sw[i] = self.addSwitch(f's{i}', dpid=f'{i:016x}', protocols='OpenFlow13')
            h = self.addHost(f'h{i}', ip=f'10.0.0.{i}/24', mac=f'00:00:00:00:00:{i:02x}')
            # Puerto 1 del switch conecta al Host local
            self.addLink(h, sw[i], bw=100)

        # 2. Crear los 21 Enlaces Inter-Switch con TCLink
        for a, b, bw, d in LINKS:
            self.addLink(sw[a], sw[b], bw=bw, delay=f'{d}ms')

def traffic(net, stop):
    #Generador de tráfico de fondo UDP aleatorio mediante iperf.
    hosts = net.hosts
    for h in hosts:
        h.popen('iperf -s -u', shell=True, stdout=DEVNULL, stderr=DEVNULL)
    time.sleep(2)

    while not stop.is_set():
        src, dst = random.sample(hosts, 2)
        bw = round(random.uniform(0.5, 6), 1)
        dur = random.randint(5, 20)
        src.popen(f'iperf -c {dst.IP()} -u -b {bw}M -t {dur}', shell=True, stdout=DEVNULL, stderr=DEVNULL)
        time.sleep(random.choice([0.3, 0.8, 1.5, 3]))

if __name__ == '__main__':
    setLogLevel('info')
    net = Mininet(topo=NSFNet(), controller=None, switch=OVSSwitch, link=TCLink, autoSetMacs=False)
    net.addController('c0', controller=RemoteController, ip=RYU_IP, port=RYU_PORT)
    net.start()
    net.staticArp()
    
    stop = threading.Event()
    if '--traffic' in sys.argv:
        info('*** Generador de tráfico de fondo ACTIVO\n')
        threading.Thread(target=traffic, args=(net, stop), daemon=True).start()

    CLI(net)
    stop.set()
    net.stop()