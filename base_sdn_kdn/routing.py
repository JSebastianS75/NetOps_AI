import argparse
from itertools import permutations
import networkx as nx
import requests

# Dirección del controlador Ryu (puerto REST 8080)
RYU = "http://192.168.56.103:8080"
COOKIE = 0x1
PRIORITY = 100
HOST_PORT = 1
N = 14

BW = {
    (1, 2): 10, (1, 3): 10, (1, 8): 5, (2, 3): 10, (2, 4): 8, (3, 6): 5,
    (4, 5): 10, (4, 11): 5, (5, 6): 8, (5, 7): 10, (6, 10): 5, (6, 14): 5,
    (7, 8): 10, (8, 9): 10, (9, 10): 8, (9, 12): 5, (9, 13): 5, (11, 12): 10,
    (11, 13): 8, (12, 14): 10, (13, 14): 10,
}

session = requests.Session()

def link_bw(a, b):
    return BW.get((a, b)) or BW.get((b, a)) or 10

def build_graph(algo):
    links = session.get(f"{RYU}/v1.0/topology/links", timeout=5).json()
    G = nx.DiGraph()
    for l in links:
        a = int(l["src"]["dpid"], 16)
        b = int(l["dst"]["dpid"], 16)
        port = int(l["src"]["port_no"], 16)
        w = 1 if algo == "hops" else 100 / link_bw(a, b)
        G.add_edge(a, b, port=port, weight=w)
    return G

def clear_flows(dpids):
    for d in dpids:
        session.post(f"{RYU}/stats/flowentry/delete", json={
            "dpid": d, "cookie": COOKIE, "cookie_mask": 0xFFFFFFFFFFFFFFFF,
        }, timeout=5)

def add_flow(dpid, src, dst, out_port):
    body = {
        "dpid": dpid, "cookie": COOKIE, "table_id": 0, "priority": PRIORITY,
        "match": {"eth_type": 2048,
                  "ipv4_src": f"10.0.0.{src}", "ipv4_dst": f"10.0.0.{dst}"},
        "actions": [{"type": "OUTPUT", "port": out_port}],
    }
    r = session.post(f"{RYU}/stats/flowentry/add", json=body, timeout=5)
    r.raise_for_status()

def install_routes(G):
    paths = {}
    for s, d in permutations(range(1, N + 1), 2):
        path = nx.dijkstra_path(G, s, d, weight="weight")
        paths[(s, d)] = path
        for i, sw in enumerate(path):
            out = HOST_PORT if sw == d else G[sw][path[i + 1]]["port"]
            add_flow(sw, s, d, out)
    return paths

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--algo", choices=["hops", "bw"], default="hops")
    args = ap.parse_args()
    G = build_graph(args.algo)
    print(f"Topologia: {G.number_of_nodes()} switches, {G.number_of_edges() // 2} enlaces")
    if G.number_of_nodes() < N:
        print("ADVERTENCIA: faltan switches, espera unos segundos.")
        return
    clear_flows(range(1, N + 1))
    paths = install_routes(G)
    print(f"Algoritmo: {args.algo} -> {len(paths)} rutas instaladas")
    for s, d in [(1, 14), (4, 10), (7, 12)]:
        print(f"  h{s} -> h{d}: {' -> '.join(f's{x}' for x in paths[(s, d)])}")

if __name__ == "__main__":
    main()