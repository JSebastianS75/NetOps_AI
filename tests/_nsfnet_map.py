LINKS = [
    (1, 2), (1, 3), (1, 8), (2, 3), (2, 4), (3, 6),
    (4, 5), (4, 11), (5, 6), (5, 7), (6, 10), (6, 14),
    (7, 8), (8, 9), (9, 10), (9, 12), (9, 13), (11, 12),
    (11, 13), (12, 14), (13, 14),
]

def build_pair_ports():
    ports = {i: 1 for i in range(1, 15)}
    pair_ports = {}
    for x, y in LINKS:
        ports[x] += 1
        ports[y] += 1
        pair_ports[(x, y)] = (f"s{x}-eth{ports[x]}", f"s{y}-eth{ports[y]}")
        pair_ports[(y, x)] = (f"s{y}-eth{ports[y]}", f"s{x}-eth{ports[x]}")
    return pair_ports
