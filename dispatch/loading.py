"""Single-truck continuous loading on a read-only dispatch snapshot."""
from dataclasses import dataclass
from math import inf, isfinite
from statistics import mean
from time import perf_counter

import pulp as pl

from .business import EPS, prepare, tables
from .routing import paths


@dataclass(frozen=True)
class Item:
    name: str
    stock: float
    volume: float
    cost: float
    price: float
    cold: bool = False
    saleable: float = 1.
    demand: float = inf

    @property
    def margin(self):
        return self.saleable * self.price - self.cost


def products(s, graph, cfg, vehicle, destination=None, plan=None):
    stock, demand, price = tables(s)
    if plan:
        stock = {(r["warehouse"], r["product"]): r["remaining"] for r in plan["inventory"]}
        demand = {(r["destination"], r["product"]): r["unmet"] for r in plan["demand"]}
    if destination:
        routes = paths(s, graph, cfg.weight, cfg.algorithm)
        trips, _ = prepare(s, routes, cfg)
        goods = trips.get((vehicle["id"], destination), {}).get("goods", {})
    rows = []
    for i, product in enumerate(s["products"]):
        p = product["id"]
        a = goods.get(p, (0.,))[0] if destination else 1.
        rate = price[destination, p] if destination else mean(
            price[d["id"], p] for d in s["destinations"])
        rows.append(Item(product["name"], stock[vehicle["warehouse"], p],
                         (.003, .002, .0012)[i % 3], product["cost"], rate,
                         product["cold"], a, demand[destination, p] if destination else inf))
    return rows


def validate_load(items, loads, weight, volume, cooled):
    """Check physical quantities directly, independently of solver bounds."""
    for r, x in zip(items, loads, strict=True):
        if (not isfinite(x) or x < 0 or x > r.stock + EPS
                or x * r.saleable > r.demand + EPS
                or (x > 0 and (not r.saleable or (r.cold and not cooled)))):
            raise ValueError(f"Invalid load for {r.name}")
    used = sum(x*r.volume for x, r in zip(loads, items))
    if sum(loads) > weight + EPS or used > volume + EPS:
        raise ValueError("Truck capacity exceeded")
    return dict(kg=sum(loads), remaining=max(0., weight-sum(loads)), volume=used,
                free=max(0., volume-used), utilization=100*used/volume if volume else 0.,
                contribution=sum(x*r.margin for x, r in zip(loads, items)))


def optimize(items, weight, volume, cooled, objective):
    values = [weight, volume]
    for r in items:
        values.extend([r.stock, r.volume, r.cost, r.price, r.saleable])
        if r.volume <= 0 or r.saleable > 1 or not r.demand >= 0:
            raise ValueError("Check product volume, demand and saleable fraction")
    if not all(isfinite(v) and v >= 0 for v in values):
        raise ValueError("Enter finite nonnegative values")
    scores = [{"Weight": 1., "Volume": r.volume, "Contribution": r.margin}[objective]
              for r in items]
    bounds = [min(r.stock, r.demand/r.saleable)
              if r.saleable and (cooled or not r.cold) else 0. for r in items]

    start = perf_counter()
    model = pl.LpProblem("Loading", pl.LpMaximize)
    x = [pl.LpVariable(f"kg_{i}", 0, b) for i, b in enumerate(bounds)]
    model += pl.lpDot(scores, x)
    model += pl.lpSum(x) <= weight
    model += pl.lpDot([r.volume for r in items], x) <= volume
    if model.solve(pl.HiGHS(msg=False, threads=1)) != pl.LpStatusOptimal:
        raise ValueError("HiGHS could not certify an optimal load")
    loads = [v.value() for v in x]
    elapsed = perf_counter()-start
    lp = validate_load(items, loads, weight, volume, cooled)
    lp.update(loads=loads, ms=elapsed*1000)

    start = perf_counter()
    left, space = weight, volume
    greedy = [0.] * len(items)
    for i in sorted(range(len(items)), key=scores.__getitem__, reverse=True):
        if scores[i] <= 0:
            break
        q = greedy[i] = max(0., min(bounds[i], left, space/items[i].volume))
        left -= q
        space -= q*items[i].volume
    elapsed = perf_counter()-start
    baseline = validate_load(items, greedy, weight, volume, cooled)
    baseline.update(loads=greedy, ms=elapsed*1000)
    return lp, baseline
