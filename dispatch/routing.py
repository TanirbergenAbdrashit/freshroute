"""Dijkstra and A* share relaxation and path reconstruction."""
from heapq import heappop, heappush
from math import dist, inf, isclose
from time import perf_counter


def route(g, start, goal, weight="km", algorithm="Dijkstra"):
    if weight not in ("km", "hours") or algorithm not in ("Dijkstra", "A*"):
        raise ValueError("Unknown route objective or algorithm")
    if start not in g or goal not in g:
        raise ValueError("Unknown road endpoint")
    begin = perf_counter()
    target = g.nodes[goal]["pos"]
    scale = 1 if weight == "km" else g.graph["max_speed"]
    def estimate(node):
        if algorithm == "Dijkstra":
            return 0
        return dist(g.nodes[node]["pos"], target)/scale

    heap = [(estimate(start), 0, start)]
    best, previous = {start: 0}, {}
    expanded = 0
    path = []
    while heap:
        _, cost, u = heappop(heap)
        if cost > best[u]:
            continue
        expanded += 1
        if u == goal:
            path.append(u)
            while u != start:
                u = previous[u]
                path.append(u)
            path.reverse()
            break
        for v, edge in g[u].items():
            new = cost + edge[weight]
            if new < best.get(v, inf):
                best[v], previous[v] = new, u
                heappush(heap, (new+estimate(v), new, v))
    edges = [g[a][b] for a, b in zip(path, path[1:])]
    return dict(start=start, end=goal, algorithm=algorithm, weight=weight,
                path=path, reachable=bool(path), expanded=expanded,
                km=sum(e["km"] for e in edges) if path else None,
                hours=sum(e["hours"] for e in edges) if path else None,
                seconds=perf_counter()-begin)


def paths(s, g, weight, algorithm):
    return {(a,b): route(g,a,b,weight,algorithm)
            for w in s["warehouses"] for d in s["destinations"]
            for a,b in ((w["id"],d["id"]), (d["id"],w["id"]))}


def benchmark(s, g):
    results = []
    for weight in ("km", "hours"):
        first = paths(s,g,weight,"Dijkstra")
        second = paths(s,g,weight,"A*")
        for key, r in first.items():
            other = second[key]
            if r["reachable"] != other["reachable"] or (r["reachable"] and
                    not isclose(r[weight], other[weight], abs_tol=1e-9)):
                raise ArithmeticError(f"Path cost mismatch for {key}")
        for batch in (first, second):
            results.extend({k:v for k,v in r.items() if k != "path"} for r in batch.values())
    return results
