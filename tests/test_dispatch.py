from copy import deepcopy
from dataclasses import replace
import json

import networkx as nx
import pytest

from dispatch.scenario import edit, generate, validate, network, SIZES
from dispatch.business import Settings, fraction, evaluate
from dispatch.routing import paths, route, benchmark
from dispatch.optimization import compare, summary
from dispatch.experiments import study_rows


@pytest.fixture
def tiny():
    s = generate(counts=(1,1,1,1,1))
    s["warehouses"][0].update(x=0,y=0)
    s["destinations"][0].update(x=10,y=0)
    s["junctions"][0].update(x=5,y=2)
    s["inventory"][0].update(kg=100)
    s["demand"][0].update(kg=80,price=200)
    s["vehicles"][0].update(capacity=100, l_per_100km=10, fuel_price=300, fixed=400)
    s["products"][0].update(cost=100,recommended_h=.5,limit_h=1,loss_per_h=.4)
    g = network(s)
    g.clear_edges()
    for a,b,d,speed in [("W1","D1",10,10),("W1","J1",6,30),("J1","D1",6,30),("D1","W1",10,20)]:
        g.add_edge(a,b,km=d,hours=d/speed,speed=speed)
    g.graph["max_speed"] = 30
    return s,g,Settings(load_h=0,unload_h=0)


@pytest.mark.parametrize("size",SIZES)
def test_reproducibility(size):
    s = generate(9,size)
    assert json.loads(json.dumps(s)) == generate(9,size) != generate(10,size)
    g = network(s)
    assert nx.utils.graphs_equal(g,network(generate(9,size)))
    assert nx.is_strongly_connected(g)
    assert all(d["km"]>0 and d["hours"]>0 for _,_,d in g.edges(data=True))


@pytest.mark.parametrize("table,field,value",[
    ("products","limit_h",0), ("vehicles","warehouse","Unknown"),
    ("products","cold","false"), ("inventory","kg",-1),
    ("demand","price",float("inf")), ("warehouses","x",float("nan")),
    ("products","id","P2"),("vehicles","fuel_price",-1)])
def test_bad_input(table,field,value):
    s = generate()
    s[table][0][field] = value
    with pytest.raises(ValueError):
        validate(s)


@pytest.mark.parametrize("key",["warehouses","destinations","products","vehicles"])
def test_edit(key):
    s = generate()
    row = {**s[key][0],"id":"extra"}
    if "x" in row:
        row["x"] += 50
    more = edit(s,key,s[key]+[row])
    assert nx.is_strongly_connected(network(more))
    assert len(more[key]) == len(s[key])+1
    assert edit(more,key,more[key][:-1]) == s


def test_dependent_delete():
    s = generate()
    with pytest.raises(ValueError,match="Reassign"):
        edit(s,"warehouses",s["warehouses"][1:])


@pytest.mark.parametrize("weight",["km","hours"])
@pytest.mark.parametrize("algorithm",["Dijkstra","A*"])
def test_shortest_paths(weight,algorithm):
    s = generate()
    g = network(s)
    for (u,v),r in paths(s,g,weight,algorithm).items():
        assert nx.is_path(g,r["path"])
        assert r[weight] == pytest.approx(nx.shortest_path_length(g,u,v,weight=weight))
        for attr in ("km","hours"):
            assert r[attr] == pytest.approx(nx.path_weight(g,r["path"],attr))
    assert route(g,"W1","W1",weight,algorithm)["hours"] == 0


def test_no_return(tiny):
    s,g,cfg = tiny
    g.remove_edge("D1","W1")
    assert not route(g,"D1","W1")["reachable"]
    r = compare(s, replace(cfg,service=.01),g)
    assert r["exclusions"][0]["reason"] == "No return route"
    assert r["methods"]["MILP"]["status"] == "Infeasible"
    assert r["methods"]["Greedy"]["status"] == "Greedy failed"


@pytest.mark.parametrize("weight,profit,km,loss,qty",[("km",5000,20,20,100),("hours",6940,22,0,80)])
@pytest.mark.parametrize("policy",["Profit-first","Service-first"])
@pytest.mark.parametrize("alg",["Dijkstra","A*"])
def test_accounting(tiny,weight,profit,km,loss,qty,policy,alg):
    s,g,cfg = tiny
    result = compare(s,replace(cfg,policy=policy,weight=weight,algorithm=alg,service=1),g)
    for r in result["methods"].values():
        assert r["feasible"], r
        m = r["metrics"]
        for k,x in dict(profit=profit,revenue=16000,km=km,fuel=km/10,transport=400+30*km,
                        spoiled=loss,dispatched=qty,saleable=80,fulfillment=1,acquisition=100*qty).items():
            assert m[k] == pytest.approx(x)
    assert result["methods"]["MILP"]["status"]=="Optimal"


def test_limits(tiny):
    s,g,cfg = tiny
    p = s["products"][0]
    assert fraction(p,.5)==1 and fraction(p,9)==0
    for key,value in [("max_km",19),("max_h",1.49),("cooled",False),("capacity",0)]:
        data = deepcopy(s)
        data["vehicles"][0][key] = value
        assert not compare(data,cfg,g)["options"]
    assert not compare(s,replace(cfg,load_h=.001),g)["options"]


@pytest.mark.parametrize("options",[dict(service=.5,budget=999),
    dict(policy="Service-first",floor=5001)])
def test_infeasible(tiny,options):
    s,g,cfg = tiny
    result = compare(s,replace(cfg,**options),g)
    assert result["methods"]["MILP"]["status"] == "Infeasible"
    assert not result["methods"]["Greedy"]["feasible"]
    assert all("profit" not in row for row in summary(result))


def test_service_tiebreak(tiny):
    s,g,cfg = tiny
    s["vehicles"].append({**s["vehicles"][0],"id":"new","fixed":5})
    r = compare(s,replace(cfg,policy="Service-first",floor=5000),g)["methods"]["MILP"]
    assert len(r["stages"])==2 and r["status"]=="Optimal"
    assert r["metrics"]["profit"] == pytest.approx(5395)
    assert r["trips"][0]["vehicle"]=="new"


def test_shared_capacity_and_fixed_cost(tiny):
    s,g,cfg = tiny
    s["products"].append({**s["products"][0],"id":"P2"})
    s["demand"][0]["kg"]=40
    s["inventory"].append(dict(warehouse="W1",product="P2",kg=100))
    s["demand"].append(dict(destination="D1",product="P2",kg=40,price=200))
    for row in summary(compare(s,cfg,g)):
        assert row["fixed"] == 400
        assert row["dispatched"] == pytest.approx(100)
        assert row["profit"] == pytest.approx(5000)


def test_manual_validation(tiny):
    s,g,cfg = tiny
    routes = paths(s,g,"km","Dijkstra")
    def check(plan):
        return evaluate(s,g,routes,cfg,plan)
    trip = ("V1","D1",{"P1":100})
    assert check([trip])["feasible"]
    assert not check([trip,trip])["feasible"]
    for q in (-1,0,101,float("nan")):
        assert not check([("V1","D1",{"P1":q})])["feasible"]
    s["vehicles"].append({**s["vehicles"][0],"id":"V2"})
    errors = check([trip,("V2","D1",{"P1":5})])["errors"]
    assert any("Stock" in e for e in errors) and any("Demand" in e for e in errors)
    routes["W1","D1"]["path"] = ["W1","bad","D1"]
    assert not check([trip])["feasible"]


def test_zero_and_loss(tiny):
    s,g,cfg = tiny
    s["demand"][0]["price"] = 1
    assert summary(compare(s,cfg,g))[1]["profit"]==0
    assert summary(compare(s,replace(cfg,service=.5),g))[1]["profit"]<0
    s["inventory"][0]["kg"]=0
    assert summary(compare(s,cfg,g))[1]["dispatched"]==0
    s["demand"][0]["kg"]=0
    for record in summary(compare(s,cfg,g)):
        assert record["fulfillment"] is None and record["spoilage_rate"] is None


def test_benchmarks():
    s = generate()
    assert len(benchmark(s,network(s)))==64
    rows = list(study_rows(s,Settings(),"Fuel price"))
    profits = [r["profit"] for r in rows if r["method"]=="MILP"]
    assert profits==sorted(profits,reverse=True)
    for a,b in zip(rows[::2],rows[1::2]):
        assert a["scenario"]==b["scenario"] and b["profit"]+1e-5>=a["profit"]


@pytest.mark.parametrize("seed",[42,43,44])
def test_solver_policies(seed):
    for policy in ("Profit-first","Service-first"):
        r = compare(generate(seed), Settings(policy=policy))
        assert r["methods"]["MILP"]["status"] == "Optimal",r["methods"]["MILP"]["errors"]
        assert r["methods"]["MILP"]["feasible"]
        json.dumps(r,allow_nan=False)


@pytest.mark.parametrize("key",["profile","vehicles","seed","junctions","neighbors"])
def test_incomplete_snapshot(key):
    s = generate()
    del s[key]
    with pytest.raises(ValueError, match="Incomplete scenario"):
        validate(s)


def test_scenario_json_round_trip():
    s = generate(seed=18, profile="High fuel")
    s = edit(s, "warehouses", [dict(w, x=w["x"]+4) for w in s["warehouses"]])
    restored = validate(json.loads(json.dumps(s)))
    assert nx.utils.graphs_equal(network(restored), network(s))
    assert summary(compare(restored))[1]["profit"] == pytest.approx(summary(compare(s))[1]["profit"])
