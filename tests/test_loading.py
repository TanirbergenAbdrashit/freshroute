from dataclasses import replace

import pytest

from dispatch.loading import Item, optimize, products, validate_load
from dispatch.business import Settings
from dispatch.scenario import generate, network


@pytest.mark.parametrize("objective,key,value", [
    ("Weight","kg",10), ("Volume","volume",15), ("Contribution","contribution",25)])
def test_two_limits(objective,key,value):
    rows = [Item("A",10,2,1,4), Item("B",10,1,1,3)]
    lp, greedy = optimize(rows,10,15,True,objective)
    assert lp[key] == pytest.approx(value)
    if objective == "Contribution":
        assert lp["loads"] == pytest.approx([5,5])
        assert greedy["contribution"] == 22.5


@pytest.mark.parametrize("stock,cold,expected", [(0,False,0),(3,False,3),(8,True,0)])
def test_stock_and_cooling(stock,cold,expected):
    rows = [Item("Test",stock,1,1,2,cold)]
    for plan in optimize(rows,10,10,False,"Weight"):
        assert plan["kg"] == expected
    with pytest.raises(ValueError):
        validate_load(rows,[expected+1],10,10,False)


def test_remaining_demand_and_loss():
    s = generate(counts=(1,1,1,1,1))
    s["products"][0].update(recommended_h=0,limit_h=10,loss_per_h=.25,cost=1)
    s["inventory"][0]["kg"] = 100
    s["demand"][0].update(price=10,kg=50)
    g = network(s)
    g.add_edge("W1","D1",km=.001,hours=1)
    plan = dict(inventory=[dict(warehouse="W1",product="P1",remaining=60)],
                demand=[dict(destination="D1",product="P1",unmet=12)])
    rows = products(s,g,Settings(load_h=0,unload_h=0),s["vehicles"][0],"D1",plan)
    for result in optimize(rows,100,1,True,"Contribution"):
        assert result["kg"] == pytest.approx(16)
        assert result["contribution"] == pytest.approx(104)
    assert s["inventory"][0]["kg"] == 100
    assert optimize([replace(rows[0],price=0)],100,1,True,"Contribution")[0]["kg"] == 0
