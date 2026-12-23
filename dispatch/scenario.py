"""Seeded synthetic dispatch instances, tabular editing and road geometry."""
from copy import deepcopy
from math import isfinite
from numbers import Real
import re

import networkx as nx
import numpy as np

SIZES = {"Small": (2, 4, 3, 4, 30), "Medium": (3, 15, 5, 15, 150),
         "Large": (5, 50, 8, 40, 500)}
PROFILES = ["Balanced", "High demand", "Limited inventory", "Limited capacity",
            "High fuel", "High deterioration", "Remote destinations"]
FIELDS = {
    "warehouses": "id name x y", "destinations": "id name x y", "junctions": "id x y",
    "products": "id name cost recommended_h limit_h loss_per_h cold",
    "vehicles": "id warehouse capacity l_per_100km fuel_price fixed max_km max_h cooled",
    "inventory": "warehouse product kg", "demand": "destination product kg price"
}


def index(rows):
    return {r["id"]: r for r in rows}


def validate(s):
    if not isinstance(s, dict) or not (set(FIELDS) | {"profile","seed","neighbors","size"}) <= s.keys():
        raise ValueError("Incomplete scenario. Load the exported scenario.json file.")
    if s["profile"] not in PROFILES or not isinstance(s["size"], str):
        raise ValueError("Invalid scenario metadata")
    if type(s["seed"]) is not int or not 0 <= s["seed"] < 2**32:
        raise ValueError("Seed must be a 32-bit nonnegative integer")
    if type(s["neighbors"]) is not int or not 1 <= s["neighbors"] <= 20:
        raise ValueError("Road neighbors must be between 1 and 20")
    ids = set()
    coords = set()
    for table, columns in FIELDS.items():
        if not isinstance(s[table], list) or not s[table]:
            raise ValueError(f"Keep at least one row in {table}")
        for i, r in enumerate(s[table]):
            if not isinstance(r, dict) or set(r) != set(columns.split()):
                raise ValueError(f"Incorrect columns in {table}")
            for k, v in r.items():
                if k in ("id", "name", "warehouse", "product", "destination"):
                    valid = isinstance(v, str) and bool(v.strip())
                    if k == "id":
                        valid = valid and re.fullmatch(r"[A-Za-z0-9_-]{1,40}", v) and v not in ids
                        if valid:
                            ids.add(v)
                elif k in ("cooled", "cold"):
                    valid = type(v) is bool
                else:
                    valid = (isinstance(v, Real) and not isinstance(v, bool) and isfinite(v)
                             and abs(v) <= 1e9 and (k in ("x", "y") or v >= 0))
                if not valid:
                    raise ValueError(f"Invalid or duplicate {k} in {table}, row {i+1}")
            if "x" in r:
                point = (r["x"], r["y"])
                if point in coords:
                    raise ValueError("Each location needs unique coordinates")
                coords.add(point)
            if table == "products" and r["recommended_h"] > r["limit_h"]:
                raise ValueError("Recommended time exceeds hard limit")
    if len(coords) > 1500:
        raise ValueError("Maximum 1500 road nodes")
    warehouses = index(s["warehouses"])
    if any(v["warehouse"] not in warehouses for v in s["vehicles"]):
        raise ValueError("Reassign vehicles before deleting a warehouse")
    for table, key in [("inventory", "warehouse"), ("demand", "destination")]:
        pairs = {(r[key], r["product"]) for r in s[table]}
        expected = {(r["id"], p["id"]) for r in s[key+"s"] for p in s["products"]}
        if pairs != expected or len(pairs) != len(s[table]):
            raise ValueError(f"Require one {table} record per location and product")
    return s


def edit(s, table, rows):
    """Atomic edit. New pairs start at zero. Retired pairs leave the scenario."""
    new = deepcopy(s)
    new[table] = rows
    if table in ("warehouses", "destinations", "products"):
        for target, key in [("inventory", "warehouse"), ("demand", "destination")]:
            old = {(r[key], r["product"]): r for r in s[target]}
            new[target] = []
            for loc in new[key+"s"]:
                for p in new["products"]:
                    pair = (loc["id"], p["id"])
                    blank = {key: pair[0], "product": pair[1], "kg": 0.0}
                    if key == "destination":
                        blank["price"] = 0.0
                    new[target].append(old.get(pair, blank))
    return validate(new)


def generate(seed=42, size="Small", profile="Balanced", counts=None, neighbors=4, span=32):
    w, d, p, v, n = counts or SIZES[size]
    if min(w, d, p, v, n, span) <= 0 or w+d+n > 1500 or profile not in PROFILES:
        raise ValueError("Invalid size, area or profile")
    geo, food, fleet, market = [np.random.default_rng(r) for r in np.random.SeedSequence(seed).spawn(4)]
    s = dict(seed=seed, size=size, profile=profile, neighbors=neighbors)
    for key, prefix, count, label in [("warehouses","W",w,"Depot"),
                                      ("destinations","D",d,"Store"), ("junctions","J",n,"")]:
        s[key] = []
        for i in range(count):
            x, y = geo.uniform(0, span, 2)
            if profile == "Remote destinations" and key == "destinations" and i % 4 == 0:
                x += span
            row = dict(id=f"{prefix}{i+1}", x=float(x), y=float(y))
            if label:
                row["name"] = f"{label} {i+1}"
            s[key].append(row)
    names = ["Berries", "Apples", "Yogurt", "Tomatoes", "Cheese", "Carrots", "Milk", "Pears"]
    s["products"] = []
    for i in range(p):
        cold = i % 2 == 0
        recommended = float(food.uniform(.35, .85) if cold else food.uniform(.8, 1.6))
        s["products"].append(dict(id=f"P{i+1}", name=names[i] if i < 8 else f"Produce {i+1}",
            cost=int(food.integers(250, 950)), cold=cold, recommended_h=round(recommended, 2),
            limit_h=round(recommended+food.uniform(1.1, 3), 2),
            loss_per_h=round(float(food.uniform(.08, .32))*(3 if profile=="High deterioration" else 1), 3)))
    s["vehicles"] = []
    for i in range(v):
        cap = int(fleet.choice([350, 500, 700, 900]))
        s["vehicles"].append(dict(id=f"V{i+1}", warehouse=f"W{i%w+1}", cooled=i%3 != 2,
            capacity=cap*(.5 if profile=="Limited capacity" else 1.0),
            l_per_100km=round(7+cap/130, 2), fuel_price=600 if profile=="High fuel" else 300,
            fixed=int(fleet.integers(900, 2600)), max_km=165, max_h=5.5))
    s["demand"] = [dict(destination=j["id"], product=r["id"],
        kg=float(market.integers(65, 220))*(2 if profile=="High demand" else 1),
        price=round(r["cost"]*market.uniform(1.12, 1.75), 2))
        for j in s["destinations"] for r in s["products"]]
    s["inventory"] = [dict(warehouse=i["id"], product=r["id"],
        kg=round(float(market.uniform(120, 230))*d/w*(.35 if profile=="Limited inventory" else 1), 2))
        for i in s["warehouses"] for r in s["products"]]
    return validate(s)


def network(s):
    """Bidirectional Euclidean spanning tree plus directed local streets."""
    validate(s)
    g = nx.DiGraph()
    for table in ("warehouses", "destinations", "junctions"):
        for r in s[table]:
            g.add_node(r["id"], pos=(r["x"], r["y"]), kind=table, label=r.get("name", r["id"]))
    nodes = list(g)
    xy = np.array([g.nodes[u]["pos"] for u in nodes], dtype=float)
    lengths = np.hypot(xy[:, 0, None]-xy[:, 0], xy[:, 1, None]-xy[:, 1])
    rng = np.random.default_rng([s["seed"], 100])
    def link(i, j):
        u, v = nodes[i], nodes[j]
        if g.has_edge(u, v):
            return
        km = float(lengths[i,j]*rng.uniform(1.03, 1.26))
        speed = int(rng.choice([20, 30, 45, 60, 75]))
        g.add_edge(u, v, km=km, hours=km/speed, speed=speed)

    # Prim's algorithm, retaining only the closest connection for each unseen node.
    best = lengths[0].copy()
    parent = np.zeros(len(nodes), dtype=int)
    for _ in nodes[1:]:
        j = int(np.argmin(np.where(best > 0, best, np.inf)))
        i = parent[j]
        link(i, j)
        link(j, i)
        parent[lengths[j] < best] = j
        best = np.minimum(best, lengths[j])
    for i, row in enumerate(lengths):
        for j in np.argsort(row)[1:s["neighbors"]+1]:
            link(i, j)
            if rng.random() < .35:
                link(j, i)
    g.graph["max_speed"] = max(e["speed"] for *_, e in g.edges(data=True))
    return g
