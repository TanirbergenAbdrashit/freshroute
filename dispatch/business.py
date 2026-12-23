"""Feasible arc preprocessing and independent manifest reconciliation."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from math import isfinite
from .scenario import index, validate

EPS = 1e-6


@dataclass(frozen=True)
class Settings:
    policy: str = "Profit-first"
    service: float = 0.0
    floor: float = 0.0
    budget: float | None = None
    weight: str = "km"
    algorithm: str = "Dijkstra"
    load_h: float = .1
    unload_h: float = .1
    seconds: float = 10

    def __post_init__(self):
        if self.policy not in ("Profit-first", "Service-first") or self.algorithm not in ("A*", "Dijkstra"):
            raise ValueError("Invalid optimization or search policy")
        values = [self.floor, self.service, self.load_h, self.unload_h, self.seconds]
        if self.budget is not None:
            values.append(self.budget)
        if not all(map(isfinite, values)) or self.weight not in ("km", "hours"):
            raise ValueError("Invalid settings")
        if not 0 <= self.service <= 1 or self.seconds <= 0 or min(self.load_h, self.unload_h, self.budget or 0)<0:
            raise ValueError("Check service, handling times, solver time and budget")


def fraction(product, elapsed):
    return max(0., 1-product["loss_per_h"]*max(0., elapsed-product["recommended_h"]))


def tables(s):
    stock = {(r["warehouse"],r["product"]):r["kg"] for r in s["inventory"]}
    demand = {(r["destination"],r["product"]):r["kg"] for r in s["demand"]}
    price = {(r["destination"],r["product"]):r["price"] for r in s["demand"]}
    return stock, demand, price


def prepare(s, routes, cfg):
    validate(s)
    stock, demand, price = tables(s)
    trips, exclusions = {}, []
    for v in s["vehicles"]:
        i = v["warehouse"]
        for j in index(s["destinations"]):
            key = v["id"], j
            out, back = routes[i,j], routes[j,i]
            def reject(reason, product="All"):
                exclusions.append(dict(vehicle=key[0], destination=j, product=product, reason=reason))
            if not out["reachable"] or not back["reachable"]:
                reject("No outbound route" if not out["reachable"] else "No return route")
                continue
            km = out["km"] + back["km"]
            elapsed = cfg.load_h + out["hours"] + cfg.unload_h
            if km > v["max_km"] or elapsed+back["hours"] > v["max_h"]:
                reject("Distance limit" if km > v["max_km"] else "Trip duration")
                continue
            cost = v["fixed"] + km*v["l_per_100km"]*v["fuel_price"]/100
            goods = {}
            for product in s["products"]:
                p = product["id"]
                a = fraction(product, elapsed)
                if product["cold"] and not v["cooled"]:
                    reject("Cooling required", p)
                elif elapsed > product["limit_h"] or a == 0:
                    reject("Freshness limit or total loss", p)
                elif min(stock[i,p], demand[j,p], v["capacity"]) <= 0:
                    reject("No stock, demand or capacity", p)
                else:
                    goods[p] = (a, a*price[j,p]-product["cost"])
            if goods:
                trips[key] = dict(origin=i, cost=cost, cap=v["capacity"], goods=goods)
    return trips, exclusions


def evaluate(s, g, routes, cfg, plan):
    """Rebuild costs, eligibility and balances from graph edges and physical loads.
    The plan contains one record per activated trip, with no implicit extra cargo.
    """
    stock, demand, price = tables(s)
    fleet, products = index(s["vehicles"]), index(s["products"])
    used, delivered = defaultdict(float), defaultdict(float)
    seen, errors, manifests, legs = set(), [], [], []
    totals = Counter()
    for vehicle, j, cargo in plan:
        if vehicle not in fleet or j not in index(s["destinations"]):
            errors.append("Unknown vehicle or destination")
            continue
        v = fleet[vehicle]
        i = v["warehouse"]
        if vehicle in seen:
            errors.append(f"{vehicle} assigned twice")
        seen.add(vehicle)
        km, times = 0., []
        for u,w in ((i,j),(j,i)):
            path = routes[u,w]["path"]
            if not path or path[0] != u or path[-1] != w or any(
                    not g.has_edge(a,b) for a,b in zip(path,path[1:])):
                errors.append(f"Invalid route {u} to {w}")
                break
            edges = [g[a][b] for a,b in zip(path,path[1:])]
            km += sum(e["km"] for e in edges)
            times.append(sum(e["hours"] for e in edges))
        if len(times) != 2:
            continue
        elapsed = times[0]+cfg.load_h+cfg.unload_h
        duration = elapsed+times[1]
        if km > v["max_km"]+EPS or duration > v["max_h"]+EPS:
            errors.append(f"{vehicle} exceeds trip limits")
        fuel = km/100*v["l_per_100km"]
        expense = fuel*v["fuel_price"]+v["fixed"]
        loaded = 0.
        for p, x in cargo.items():
            if p not in products or not isfinite(x) or x < 0:
                errors.append("Invalid product or load")
                continue
            r = products[p]
            if elapsed > r["limit_h"]+EPS or (r["cold"] and not v["cooled"]):
                errors.append(f"{vehicle} cannot deliver {p}")
            loss = min(1., max(elapsed-r["recommended_h"],0.)*r["loss_per_h"])
            sale = x*(1-loss)
            loaded += x
            used[i,p] += x
            delivered[j,p] += sale
            totals.update(dict(revenue=sale*price[j,p], acquisition=x*r["cost"],
                               dispatched=x, saleable=sale, spoiled=x-sale))
            manifests.append(dict(vehicle=vehicle, origin=i, destination=j, product=p,
                                  dispatched=x, saleable=sale, spoiled=x-sale,
                                  revenue=sale*price[j,p], acquisition=x*r["cost"]))
        if loaded > v["capacity"]+EPS or loaded <= 0:
            errors.append(f"{vehicle} invalid capacity or empty trip")
        totals.update(dict(km=km, fuel=fuel, transport=expense, capacity=v["capacity"],
                           fixed=v["fixed"], fuel_cost=fuel*v["fuel_price"]))
        legs.append(dict(vehicle=vehicle, origin=i, destination=j, km=km, fuel=fuel,
                         cost=expense, load=loaded, capacity=v["capacity"], delivery_h=elapsed,
                         round_h=duration, outbound=routes[i,j]["path"], return_path=routes[j,i]["path"]))
    for k, qty in used.items():
        if qty > stock[k]+EPS:
            errors.append(f"Stock exceeded at {k}")
    for k, qty in delivered.items():
        if qty > demand[k]+EPS:
            errors.append(f"Demand exceeded at {k}")
    profit = totals["revenue"]-totals["acquisition"]-totals["transport"]
    requested = sum(demand.values())
    if cfg.budget is not None and totals["transport"] > cfg.budget+EPS:
        errors.append("Transport budget exceeded")
    if cfg.policy == "Profit-first" and totals["saleable"]+EPS < cfg.service*requested:
        errors.append("Service target missed")
    if cfg.policy == "Service-first" and profit+.0001 < cfg.floor:
        errors.append("Profit floor missed")
    def ratio(a,b):
        return a/b if b else None
    metrics = {k:totals[k] for k in "revenue acquisition km fuel transport fixed fuel_cost dispatched saleable spoiled".split()}
    metrics.update(profit=profit, fulfillment=ratio(totals["saleable"],requested),
                   utilization=ratio(totals["dispatched"],totals["capacity"]), vehicles=len(seen),
                   spoilage_rate=ratio(totals["spoiled"],totals["dispatched"]))
    balance = [dict(destination=j, product=p, demand=q, delivered=delivered[j,p],
                    unmet=max(0.,q-delivered[j,p])) for (j,p),q in demand.items()]
    remaining = [dict(warehouse=i,product=p,remaining=q-used[i,p]) for (i,p),q in stock.items()]
    return dict(feasible=not errors, errors=errors, metrics=metrics, shipments=manifests,
                trips=legs, demand=balance, inventory=remaining)
