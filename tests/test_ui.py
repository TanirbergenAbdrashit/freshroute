"""Exercise actual Streamlit pages and actions without an external browser."""
from streamlit.testing.v1 import AppTest


def visit(app, page):
    app.sidebar.radio[0].set_value(page).run()
    assert not app.exception and not app.error, (app.exception, app.error)


def click(app, label):
    next(b for b in app.button if b.label == label).click().run()
    assert not app.exception and not app.error, (app.exception, app.error)


def test_dispatch_workflow():
    app = AppTest.from_file("app.py", default_timeout=75).run()
    assert not app.exception and not app.error
    assert app.metric[0].label == "Profit · KZT"
    visit(app, "Scenario Generator")
    app.number_input[0].set_value(3)
    click(app, "Generate scenario")
    assert len(app.session_state["data"]["warehouses"]) == 3
    assert app.session_state["result"] is None
    visit(app,"Network and Locations")
    click(app,"Save warehouses")
    visit(app,"Data Management")
    click(app,"Save products")
    for key in ["vehicles","inventory","demand"]:
        next(widget for widget in app.radio if widget.label=="Table").set_value(key).run()
        click(app,"Save "+key)
    visit(app,"Optimization")
    app.selectbox[0].select("Service-first")
    click(app,"Run Greedy & MILP")
    assert app.session_state["result"]["methods"]["MILP"]["feasible"]
    visit(app,"Results and Experiments")
    click(app,"Benchmark all outbound and return paths")
    click(app,"Run experiment")
    assert len(app.session_state["experiment"]) == 8
    visit(app,"Dashboard")


def test_infeasible_then_recover():
    app = AppTest.from_file("app.py", default_timeout=60).run()
    visit(app,"Optimization")
    app.number_input[0].set_value(100.)
    app.number_input[-1].set_value(0.)
    click(app,"Run Greedy & MILP")
    assert app.session_state["result"]["methods"]["MILP"]["status"]=="Infeasible"
    visit(app,"Results and Experiments")
    visit(app,"Optimization")
    app.number_input[0].set_value(0.)
    click(app,"Run Greedy & MILP")
    assert app.session_state["result"]["methods"]["MILP"]["metrics"]["vehicles"] == 0
    visit(app,"Results and Experiments")


def test_loading_workspace():
    app = AppTest.from_file("app.py", default_timeout=60).run()
    assert len(app.sidebar.radio[0].options) == 7
    visit(app,"Truck Loading Optimization")
    click(app,"Optimize Loading")
    assert len(app.metric) == 7
    app.selectbox[0].select("After MILP")
    app.selectbox[3].select("D1")
    app.selectbox[4].select("Contribution")
    click(app,"Optimize Loading")
    assert len(app.metric) == 7
