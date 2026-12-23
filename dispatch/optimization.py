"""Deterministic trip packing and PuLP/HiGHS allocation on common routes."""
from collections import defaultdict
from dataclasses import asdict
from math import inf, isfinite, isclose
from time import perf_counter

import highspy
import pulp as pl

from .business import Settings, evaluate, prepare, tables
from .routing import paths
from .scenario import network


def greedy(s, trips, cfg):
    stock, demand, _ = tables(s)
    remaining = inf if cfg.budget is None else cfg.budget
    target = cfg.service * sum(demand.values())
    serving = cfg.policy == "Service-first"
    available = {r["id"] for r in s["vehicles"]}
    profit = delivered = 0.
    plan = []
    while available:
        best = None
        for (v,j), t in trips.items():
            if v not in available or t["cost"] > remaining:
                continue
            i = t["origin"]
            goods = t["goods"]
            space, gain, volume, cargo = t["cap"], -t["cost"], 0., {}
            priority = (lambda p: goods[p]) if serving else (lambda p: goods[p][::-1])
            for p in sorted(goods, key=priority, reverse=True):
                a, margin = goods[p]
                x = min(space,stock[i,p],demand[j,p]/a)
                if not serving and margin <= 0:
                    x = min(x, max(0.,target-delivered-volume)/a)
                if x <= 1e-9:
                    continue
                cargo[p] = x
                gain += margin*x
                volume += a*x
                space -= x
            if not cargo:
                continue
            if serving:
                if gain < 0 and profit+gain < cfg.floor:
                    continue
                score = (volume,gain)
            else:
                if gain <= 0 and delivered >= target-1e-7:
                    continue
                score = (gain,volume)
            if best is None or score > best[0]:
                best = score,v,j,cargo,gain,volume
        if best is None:
            break
        _,v,j,cargo,gain,volume = best
        t = trips[v,j]
        for p,x in cargo.items():
            stock[t["origin"],p] -= x
            demand[j,p] -= x*t["goods"][p][0]
        plan.append((v,j,cargo))
        available.remove(v)
        remaining -= t["cost"]
        profit += gain
        delivered += volume
    return plan


def finite(x):
    return x if isfinite(x) else None


class SeededHiGHS(pl.HiGHS):
    """Send an independently validated feasible incumbent to the native solver."""
    initial = None

    def callSolver(self, lp):
        if self.initial is not None:
            variables = lp.variables()
            lp.solverModel.setSolution(len(variables), [v.index for v in variables],
                                       [self.initial.get(v.name,0.) for v in variables])
        super().callSolver(lp)


def milp(s, trips, cfg, initial=None):
    stock, demand, _ = tables(s)
    serving = cfg.policy == "Service-first"
    if not trips:
        ok = cfg.floor <= 0 if serving else cfg.service*sum(demand.values()) == 0
        return ([] if ok else None), ("Optimal" if ok else "Infeasible"), []
    m = pl.LpProblem("Dispatch", pl.LpMaximize)
    assigned, supply, sales = defaultdict(list), defaultdict(list), defaultdict(list)
    y, x, costs, margins = {}, {}, [], []
    # For large instances avoid a separate tightening row per product.
    # Individual bounds and the aggregate activation row still enforce all limits.
    compact = sum(len(t["goods"]) for t in trips.values()) > 5000
    for k, ((v,j), t) in enumerate(trips.items()):
        y[v,j] = pl.LpVariable(f"trip_{k}",cat="Binary")
        assigned[v].append(y[v,j])
        costs.append(t["cost"]*y[v,j])
        loads = []
        for p,(a,margin) in t["goods"].items():
            bound = min(t["cap"], stock[t["origin"],p], demand[j,p]/a)
            q = x[v,j,p] = pl.LpVariable(f"load_{len(x)}",0,bound)
            loads.append(q)
            supply[t["origin"],p].append(q)
            sales[j,p].append(a*q)
            margins.append(margin*q)
            if not compact and bound < t["cap"]:
                m += q <= bound*y[v,j]
        m += pl.lpSum(loads) <= t["cap"]*y[v,j]
    for group in assigned.values():
        m += pl.lpSum(group) <= 1
    for key,group in supply.items():
        m += pl.lpSum(group) <= stock[key]
    for key,group in sales.items():
        m += pl.lpSum(group) <= demand[key]
    transport = pl.lpSum(costs)
    profit = pl.lpSum(margins)-transport
    volume = pl.lpSum(q for group in sales.values() for q in group)
    if cfg.budget is not None:
        m += transport <= cfg.budget
    if serving:
        m += profit >= cfg.floor
    else:
        m += volume >= cfg.service*sum(demand.values())

    stages, saved = [], None
    objectives = [("saleable",volume),("profit",profit)] if serving else [("profit",profit)]
    for label,objective in objectives:
        m.setObjective(objective)
        solver = SeededHiGHS(msg=False,timeLimit=cfg.seconds,threads=1,gapRel=0.0,
                             mip_feasibility_tolerance=1e-9,primal_feasibility_tolerance=1e-9)
        if initial is not None:
            solver.initial = {}
            for v,j,cargo in initial:
                solver.initial[y[v,j].name] = 1.
                for p,kg in cargo.items():
                    solver.initial[x[v,j,p].name] = kg
        m.solve(solver)
        native = m.solverModel
        status = native.getModelStatus()
        info = native.getInfo()
        optimal = status == highspy.HighsModelStatus.kOptimal
        incumbent = info.primal_solution_status == highspy.SolutionStatus.kSolutionStatusFeasible
        value = pl.value(objective) if incumbent else None
        stages.append(dict(objective=label,status=native.modelStatusToString(status),
                           value=value, bound=finite(-info.mip_dual_bound),
                           gap=finite(info.mip_gap) if incumbent else None))
        if not incumbent:
            if saved is not None:
                return saved,"Service optimal · profit unresolved",stages
            if status == highspy.HighsModelStatus.kInfeasible:
                return None,"Infeasible",stages
            return None,"No incumbent · "+stages[-1]["status"],stages
        plan = []
        saved_cost = 0.
        for (v,j),t in trips.items():
            active = y[v,j].value()
            cargo = {p:x[v,j,p].value() for p in t["goods"] if x[v,j,p].value()>1e-9}
            if abs(active-round(active))>1e-6 or (sum(cargo.values())>1e-6 and active < .5):
                raise ArithmeticError(f"Invalid trip activation {active}, {cargo}")
            if cargo and active > .5:
                plan.append((v,j,cargo))
            elif active > .5:
                # A limited incumbent can contain useless activations. Keep the
                # native bound and gap and reconcile the removed expense explicitly.
                saved_cost += t["cost"]
        stages[-1]["removed_empty_cost"] = saved_cost
        initial = plan
        if saved is not None and pl.value(volume) < stages[0]["value"]-1e-6:
            raise ArithmeticError("Secondary solve lost service")
        saved = plan
        if not optimal:
            return plan,"Feasible · "+stages[-1]["status"],stages
        if label == "saleable":
            m += volume >= max(0., value-1e-7)
    return saved,"Optimal",stages


def compare(s, cfg=Settings(), g=None):
    start = perf_counter()
    if g is None:
        g = network(s)
    routes = paths(s,g,cfg.weight,cfg.algorithm)
    routed = perf_counter()
    trips, excluded = prepare(s,routes,cfg)
    result = dict(settings=asdict(cfg), routing_s=sum(r["seconds"] for r in routes.values()),
                  preprocessing_s=perf_counter()-routed, exclusions=excluded,
                  options=len(trips), methods={})
    baseline = None
    for name in ("Greedy","MILP"):
        tick = perf_counter()
        record = dict(feasible=False,errors=[],stages=[],metrics={})
        try:
            if name == "Greedy":
                plan,status,stages = greedy(s,trips,cfg),"Feasible",[]
            else:
                plan,status,stages = milp(s,trips,cfg,baseline)
            record.update(status=status,stages=stages)
            if plan is not None:
                record.update(evaluate(s,g,routes,cfg,plan))
                if name=="Greedy" and record["feasible"]:
                    baseline = plan
                if len(stages)==2 and record["metrics"]["saleable"] < stages[0]["value"]-1e-6:
                    record["errors"].append("Service fell during secondary optimization")
                    record["feasible"] = False
                if stages and stages[-1]["value"] is not None:
                    last = stages[-1]
                    expected = last["value"] + (last["removed_empty_cost"] if last["objective"]=="profit" else 0)
                    if not isclose(record["metrics"][last["objective"]], expected,
                                   rel_tol=1e-8,abs_tol=1e-4):
                        record["errors"].append("Objective does not reconcile")
                        record["feasible"] = False
                if not record["feasible"]:
                    record["status"] = "Greedy failed" if name=="Greedy" else "Validation failed"
        except (pl.PulpSolverError, ArithmeticError, RuntimeError, OSError) as exc:
            record.update(status="Execution error",feasible=False,errors=[str(exc)])
        record["seconds"] = perf_counter()-tick
        result["methods"][name] = record
    result["total_s"] = perf_counter()-start
    return result


def summary(result):
    rows = []
    for name,r in result["methods"].items():
        stages = r["stages"]
        rows.append(dict(method=name,status=r["status"],feasible=r["feasible"],
                         seconds=r["seconds"],gap=stages[-1]["gap"] if stages else None,
                         **(r["metrics"] if r["feasible"] else {})))
    return rows
