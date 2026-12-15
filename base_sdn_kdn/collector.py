import argparse, csv, os, time
import requests
from routing import build_graph, clear_flows, install_routes, N

RYU = "http://192.168.56.103:8080"

LINKS = [
    (1, 2, 10, 5), (1, 3, 10, 8), (1, 8, 5, 15), (2, 3, 10, 4), (2, 4, 8, 10),
    (3, 6, 5, 12), (4, 5, 10, 6), (4, 11, 5, 20), (5, 6, 8, 7), (5, 7, 10, 9),
    (6, 10, 5, 14), (6, 14, 5, 18), (7, 8, 10, 5), (8, 9, 10, 6), (9, 10, 8, 8),
    (9, 12, 5, 11), (9, 13, 5, 13), (11, 12, 10, 7), (11, 13, 8, 9),
    (12, 14, 10, 6), (13, 14, 10, 5),
]

INFO = {}
for a, b, bw, d in LINKS:
    INFO[(a, b)] = (bw, d)
    INFO[(b, a)] = (bw, d)

s = requests.Session()

def port_map():
    m = {}
    for l in s.get(f"{RYU}/v1.0/topology/links", timeout=5).json():
        a = int(l["src"]["dpid"], 16)
        b = int(l["dst"]["dpid"], 16)
        m[(a, int(l["src"]["port_no"], 16))] = b
    return m

def read_ports():
    data = {}
    for d in range(1, N + 1):
        r = s.get(f"{RYU}/stats/port/{d}", timeout=5).json()
        for p in r.get(str(d), []):
            if not isinstance(p["port_no"], int):
                continue
            data[(d, p["port_no"])] = (p["tx_bytes"], p["tx_packets"],
                                       p["tx_dropped"] + p["rx_dropped"])
    return data

def reroute(algo):
    G = build_graph(algo)
    clear_flows(range(1, N + 1))
    install_routes(G)
    print(f" -> rutas reinstaladas con '{algo}'")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--minutes", type=float, default=30)
    ap.add_argument("--interval", type=float, default=2)
    ap.add_argument("--out", default="dataset.csv")
    ap.add_argument("--rotate", type=float, default=5)
    args = ap.parse_args()

    pm = port_map()
    print(f"Enlaces dirigidos detectados: {len(pm)}")
    new = not os.path.exists(args.out)
    f = open(args.out, "a", newline="")
    w = csv.writer(f)
    if new:
        w.writerow(["ts", "src", "dst", "bw", "delay", "tx_mbps", "util",
                    "tx_pkts", "drops"])

    algos, k = ["hops", "bw"], 0
    reroute(algos[k])
    prev, prev_t = read_ports(), time.time()
    t0 = last_rot = prev_t
    rows = it = 0

    try:
        while time.time() - t0 < args.minutes * 60:
            time.sleep(args.interval)
            cur, now = read_ports(), time.time()
            dt = now - prev_t
            for (d, p), nb in pm.items():
                if (d, p) not in cur or (d, p) not in prev:
                    continue
                db = cur[(d, p)][0] - prev[(d, p)][0]
                dpk = cur[(d, p)][1] - prev[(d, p)][1]
                ddr = cur[(d, p)][2] - prev[(d, p)][2]
                bw, delay = INFO[(d, nb)]
                mbps = db * 8 / dt / 1e6
                w.writerow([round(now, 2), d, nb, bw, delay, round(mbps, 4),
                            round(mbps / bw, 4), dpk, ddr])
                rows += 1
            f.flush()
            prev, prev_t = cur, now
            it += 1
            if it % 15 == 0:
                print(f"[{ (now - t0) / 60:5.1f} min] filas: {rows}")
            if args.rotate and now - last_rot > args.rotate * 60:
                k = 1 - k
                reroute(algos[k])
                last_rot = now
                prev, prev_t = read_ports(), time.time()
    except KeyboardInterrupt:
        print("Detenido por el usuario.")
    f.close()
    print(f"Listo: {rows} filas en {args.out}")

if __name__ == "__main__":
    main()
