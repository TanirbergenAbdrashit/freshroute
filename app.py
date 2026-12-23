"""Streamlit entry point for the offline dispatch workspace."""
import json
from dataclasses import asdict
from io import BytesIO
from zipfile import ZipFile, ZIP_DEFLATED

import pandas as pd
import streamlit as st

from dispatch.charts import draw, service_chart, comparison
from dispatch.scenario import SIZES, PROFILES, FIELDS, generate, edit, validate, network, index
from dispatch.routing import benchmark, route
from dispatch.optimization import Settings, compare, summary
from dispatch.experiments import study_rows, STUDIES

st.set_page_config(page_title="FreshRoute · Dispatch", page_icon="🌿", layout="wide")
st.markdown("""
<style>
.block-container {padding-top:2.7rem;max-width:1540px}
h1,h2,h3 {letter-spacing:-.035em}
[data-testid="stMetric"] {background:white;border:1px solid #dfe9e5;border-radius:16px;
padding:15px 18px;box-shadow:0 4px 14px #163d3606}
[data-testid="stMetricValue"] {font-weight:650;font-size:clamp(20px,2.2vw,34px);color:#164a43}
[data-testid="stSidebar"] [role="radiogroup"] label {padding:9px 12px;border-radius:9px}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {background:#d5e8df}
.kicker {color:#007660;font-size:12px;letter-spacing:.14em;font-weight:700}
</style>""",unsafe_allow_html=True)

ss = st.session_state
pages = ["Dashboard","Scenario Generator","Network and Locations","Data Management",
         "Optimization","Results and Experiments","Truck Loading Optimization"]


def install(data, settings=None):
    graph = network(data)
    ss.data, ss.graph = data, graph
    ss.settings = settings or ss.get("settings",Settings())
    ss.rev = ss.get("rev",0)+1
    ss.result = ss.searches = ss.experiment = None


def commit(data, settings=None):
    install(data,settings)
    ss.notice = "Scenario saved in this session. Run optimization to refresh the delivery plan."
    st.rerun()


def chart(fig):
    st.plotly_chart(fig,width="stretch",theme=None,config={"displaylogo":False,"scrollZoom":True})


def table(rows):
    st.dataframe(pd.DataFrame(rows),width="stretch",hide_index=True)


def cards(entries):
    for col, (name,value) in zip(st.columns(len(entries)),entries):
        col.metric(name,value)


def pct(x):
    return "N/A" if x is None else f"{x:.1%}"


def kpis(r):
    m = r["metrics"]
    cards([("Profit · KZT",f'{m["profit"]:,.0f}'),("Demand filled",pct(m["fulfillment"])),
           ("Spoilage",f'{m["spoiled"]:,.1f} kg'),("Transport · KZT",f'{m["transport"]:,.0f}')])


def snapshot():
    return json.dumps(dict(scenario=s,settings=asdict(ss.settings)),indent=2,allow_nan=False)


def exports():
    buffer = BytesIO()
    with ZipFile(buffer,"w",ZIP_DEFLATED) as z:
        z.writestr("scenario.json",snapshot())
        def csv(name,rows):
            z.writestr(name+".csv",pd.DataFrame(rows).to_csv(index=False))
        for name in FIELDS:
            csv(name,s[name])
        csv("roads",[dict(start=a,end=b,**e) for a,b,e in g.edges(data=True)])
        if result:
            z.writestr("results.json",json.dumps(result,indent=2,allow_nan=False))
            csv("comparison",summary(result))
            csv("exclusions",result["exclusions"])
            for method,r in result["methods"].items():
                for key in ("trips","shipments","inventory","demand","stages"):
                    if r.get(key):
                        csv(method+"/"+key,r[key])
        for key in ("searches","experiment"):
            if ss[key]:
                csv(key,ss[key])
                z.writestr(key+".json",json.dumps(ss[key],indent=2))
    st.download_button("Download all tables & results",buffer.getvalue(),"dispatch.zip","application/zip")


def dashboard():
    best = result and result["methods"]["MILP"]
    valid = best and best["feasible"]
    if valid:
        st.caption(f'MILP  /  {best["status"]}  ·  {ss.settings.policy}  ·  {ss.settings.weight} routing')
        kpis(best)
    else:
        if best:
            st.warning("MILP · "+best["status"]+"  "+" ".join(best["errors"]))
        st.info("Open Optimization to calculate and validate delivery plans for this scenario.")
        cards([("Warehouses",len(s["warehouses"])),("Destinations",len(s["destinations"])),
               ("Products",len(s["products"])),("Vehicles",len(s["vehicles"]))])
    a,b = st.columns([1.55,1])
    with a.container(border=True):
        st.subheader("Delivery network")
        st.caption("Synthetic coordinates in km · Zoom to inspect roads and delivery routes")
        chart(draw(g,best["trips"] if valid else []))
    with b.container(border=True):
        if valid:
            st.subheader("Destination service")
            chart(service_chart(best["demand"]))
            m = best["metrics"]
            st.markdown(f'**{m["vehicles"]} of {len(s["vehicles"])} vehicles** · {m["km"]:.1f} km · {m["fuel"]:.1f} L')
            st.caption(f'Active capacity utilization · {pct(m["utilization"])}')
        else:
            st.subheader("Requested quantities")
            table(s["demand"])
    if result:
        st.subheader("Allocation comparison")
        table(summary(result))


def generator():
    preset = st.selectbox("Size preset",list(SIZES))
    with st.form("generate_"+preset):
        cols = st.columns(5)
        counts = [col.number_input(name,1,limit,default) for col,name,default,limit in zip(cols,
            ["Warehouses","Destinations","Products","Vehicles","Junctions"],SIZES[preset],[15,100,20,100,1000])]
        a,b,c = st.columns(3)
        seed = a.number_input("Seed",0,2**32-1,s["seed"])
        span = b.number_input("Area side · km",1,200,32)
        neighbors = c.slider("Local neighbors",1,12,4)
        profile = st.selectbox("Operating conditions",PROFILES)
        st.caption("Generating replaces the active scenario. Save a snapshot below to keep your edits.")
        if st.form_submit_button("Generate scenario",type="primary"):
            commit(generate(seed,preset,profile,counts,neighbors,span))
    st.subheader("Scenario library")
    st.download_button("Save JSON snapshot",snapshot(),f'scenario-{s["seed"]}.json',"application/json")
    upload = st.file_uploader("Load a saved JSON snapshot",type="json")
    if upload and st.button("Restore snapshot"):
        obj = json.loads(upload.getvalue())
        commit(validate(obj["scenario"]),Settings(**obj["settings"]))


def editor(key):
    fixed = key in ("inventory","demand")
    st.caption("Use unique IDs. Changing an ID removes the old record. New stock and demand start at zero."
               if not fixed else "Quantities are in kg. Selling prices are KZT per saleable kg.")
    if key in ("warehouses","destinations","products"):
        st.caption("Removing a record also removes its stock or demand rows. Reassign affected vehicles first.")
    frame = pd.DataFrame(s[key])[FIELDS[key].split()]
    for col in frame.select_dtypes(include="number"):
        frame[col] = frame[col].astype(float)
    config = {}
    if key=="vehicles":
        config["warehouse"] = st.column_config.SelectboxColumn("warehouse",options=list(index(s["warehouses"])),required=True)
    with st.form(f"{key}_{ss.rev}"):
        rows = st.data_editor(frame,num_rows="fixed" if fixed else "dynamic",hide_index=True,
            width="stretch",disabled=["warehouse","destination","product"] if fixed else [],
            column_config=config)
        if st.form_submit_button("Save "+key,type="primary"):
            commit(edit(s,key,rows.to_dict("records")))


def locations():
    a,b,c,d = st.columns(4)
    w = a.selectbox("Warehouse",list(index(s["warehouses"])))
    j = b.selectbox("Destination",list(index(s["destinations"])))
    alg = c.selectbox("Search",["Dijkstra","A*"])
    weight = d.selectbox("Minimize",["km","hours"])
    out,back = [route(g,u,v,weight,alg) for u,v in ((w,j),(j,w))]
    cards([(name,f'{r["km"]:.2f} km · {r["hours"]*60:.0f} min') for name,r in
           [("Outbound",out),("Return",back)]])
    arrows = st.checkbox("Show road directions and speed tooltips")
    chart(draw(g,[dict(vehicle=w+" / "+j,outbound=out["path"],return_path=back["path"])],arrows))
    st.subheader("Edit network locations")
    st.caption("Coordinates are Cartesian km. Saving regenerates the road network.")
    editor(st.radio("Location type",["warehouses","destinations","junctions"],horizontal=True))


def manage():
    kind = st.radio("Table",["products","vehicles","inventory","demand"],horizontal=True)
    st.info({"products":"Cost in KZT/kg · Times in hours · Loss is the fraction lost per hour after the recommended time.",
             "vehicles":"Capacity in kg · Consumption in L/100 km · Fuel price in KZT/L · Fixed expense in KZT per trip.",
             "inventory":"Available dispatched kilograms per warehouse.",
             "demand":"Saleable kilograms requested at each destination."}[kind])
    editor(kind)


def optimize():
    cfg = ss.settings
    with st.form("solve"+str(ss.rev)):
        st.subheader("Dispatch priorities")
        a,b,c = st.columns(3)
        policy = a.selectbox("Objective",["Profit-first","Service-first"],index=int(cfg.policy=="Service-first"))
        service = b.number_input("Profit-first · minimum service (%)",0.,100.,cfg.service*100)
        floor = c.number_input("Service-first · profit floor (KZT)",value=float(cfg.floor))
        st.caption("Profit-first maximizes profit at the chosen service level. Service-first maximizes delivered kg, then profit.")
        a,b,c = st.columns(3)
        alg = a.selectbox("Search algorithm",["Dijkstra","A*"],index=int(cfg.algorithm=="A*"))
        weight = b.selectbox("Minimize per leg",["km","hours"],index=int(cfg.weight=="hours"))
        seconds = c.number_input("Seconds per solve",min_value=.01,value=float(cfg.seconds))
        a,b,c = st.columns(3)
        load = a.number_input("Loading (min)",0.,value=60.*cfg.load_h)
        unload = b.number_input("Unloading (min)",0.,value=60.*cfg.unload_h)
        budget = c.number_input("Trip budget (KZT)",0.,value=cfg.budget,placeholder="No limit")
        st.caption("Budget covers fuel and fixed trip expenses. Leave blank for no limit. Zero is a binding budget.")
        if st.form_submit_button("Run Greedy & MILP",type="primary"):
            settings = Settings(policy,service/100,floor,budget,weight,alg,load/60,unload/60,seconds)
            with st.spinner("Routing, optimizing and validating…"):
                run = compare(s,settings,g)
            ss.settings,ss.result,ss.experiment = settings,run,None
            st.rerun()
    if result:
        st.subheader("Last completed run")
        st.caption(f'{result["options"]} eligible trips · {result["routing_s"]:.4f} s routing · {result["total_s"]:.3f} s total')
        table(summary(result))
        report()
        st.info("Open Results and Experiments to inspect routes, compare methods or export a plan.")


def report():
    for name,r in result["methods"].items():
        if not r["feasible"]:
            message = " · ".join(r["errors"]) or ("Review resource limits, eligibility and policy thresholds."
                     if r["status"]=="Infeasible" else "No validated allocation is available.")
            st.warning(name+" / "+r["status"]+" — "+message)
    with st.expander("Applied settings, solver evidence and exclusions"):
        st.json(result["settings"])
        stages = result["methods"]["MILP"]["stages"]
        if stages:
            st.caption("HiGHS · gap is a fraction · bound is in the stage objective units")
            table(stages)
        if result["exclusions"]:
            table(result["exclusions"])


def plans():
    if not result:
        st.info("Run an optimization to view shipment details.")
        return
    report()
    valid = [name for name in ("MILP","Greedy") if result["methods"][name]["feasible"]]
    if not valid:
        return
    name = st.radio("Validated plan",valid,horizontal=True)
    r = result["methods"][name]
    st.caption(r["status"])
    kpis(r)
    if r["trips"]:
        vehicle = st.selectbox("Highlight vehicle",["All vehicles"]+[t["vehicle"] for t in r["trips"]])
        trips = [t for t in r["trips"] if vehicle in ("All vehicles",t["vehicle"])]
        chart(draw(g,trips))
        table(trips)
        st.subheader("Product manifest")
        table(r["shipments"])
    else:
        st.info("No trips selected under this policy.")
    with st.expander("Demand balance and remaining stock"):
        table(r["demand"])
        table(r["inventory"])


def allocation():
    if not result:
        st.info("Run an optimization to compare allocation methods.")
        return
    frame = pd.DataFrame(summary(result))
    if frame.feasible.all():
        metric = st.selectbox("Compare allocations",["profit","saleable","spoiled","fulfillment","fuel","seconds"])
        chart(comparison(frame,metric))
    else:
        st.warning("A direct objective comparison requires two feasible plans.")
    table(frame)
    st.download_button("Export comparison CSV",frame.to_csv(index=False),"comparison.csv","text/csv")


def searches():
    if st.button("Benchmark all outbound and return paths"):
        with st.spinner("Comparing identical endpoint pairs…"):
            ss.searches = benchmark(s,g)
    if ss.searches:
        df = pd.DataFrame(ss.searches)
        st.success("Both searches agree on the optimal path cost for every tested pair.")
        table(df.groupby(["weight","algorithm"]).agg(queries=("start","count"),
            total_seconds=("seconds","sum"),mean_expanded=("expanded","mean")).reset_index())
        with st.expander("Individual searches"):
            table(df)


def sensitivity():
    study = st.selectbox("Experiment",STUDIES)
    st.caption("Uses the last applied optimization settings. Scale regenerates the three presets. Profiles regenerates Small cases. Both reuse the active seed.")
    if st.button("Run experiment",type="primary"):
        with st.spinner("Evaluating paired cases…"):
            ss.experiment = list(study_rows(s,ss.settings,study))
    if ss.experiment:
        df = pd.DataFrame(ss.experiment)
        st.subheader("Last experiment · "+df.study.iloc[0])
        metric = st.selectbox("Plot results",[m for m in ["profit","saleable","spoiled","fulfillment","transport","seconds","gap"] if m in df])
        chart(comparison(df,metric,"case"))
        st.caption("Objective metrics are omitted for infeasible or unvalidated solutions.")
        table(df)
        st.download_button("Download experiment CSV",df.to_csv(index=False),"experiment.csv","text/csv")


def results():
    tabs = st.tabs(["Delivery plan","Greedy vs MILP","Dijkstra vs A*","Sensitivity & scale","Export"])
    for tab,view in zip(tabs,[plans,allocation,searches,sensitivity,exports]):
        with tab:
            view()


def loading():
    from dataclasses import replace
    import plotly.graph_objects as go
    from dispatch.loading import optimize as solve_load, products

    methods = {k:r for k,r in (result or {}).get("methods", {}).items() if r["feasible"]}
    source = st.selectbox("Available inventory and demand", ["Original scenario"] +
                          ["After "+k for k in methods])
    plan = methods.get(source.removeprefix("After "))
    a,b,c = st.columns(3)
    fleet = index(s["vehicles"])
    vid = a.selectbox("Vehicle", list(fleet))
    truck = fleet[vid]
    depots = index(s["warehouses"])
    b.selectbox("Assigned warehouse", [truck["warehouse"]], disabled=True,
                format_func=lambda k: f'{k} · {depots[k]["name"]}')
    stores = index(s["destinations"])
    dest = c.selectbox("Destination", [None,*stores],
                       format_func=lambda k: f'{k} · {stores[k]["name"]}' if k else "No destination")
    key = f"cargo-{ss.rev}-{vid}"
    cap = float(truck["capacity"])
    a,b,c = st.columns(3)
    weight = a.number_input("Weight limit (kg)", 0., cap, cap, key=key+"kg") if cap else 0.
    volume = b.number_input("Volume limit (m³)", min_value=0., value=cap*.002,
                            format="%.4f", key=key+"m3")
    objective = c.selectbox("Maximize", ["Weight","Volume","Contribution"])
    items = products(s,g,ss.settings,truck,dest,plan)
    st.caption(("Refrigerated" if truck["cooled"] else "Ambient only") +
               " · Independent simulation. Plans and inventory stay unchanged.")
    st.caption("Edit synthetic litres per kg. Contribution equals saleable revenue less acquisition cost, before transport.")
    st.caption("Zero saleable share indicates an excluded product or trip." if dest else
               "No destination uses average store prices, unlimited demand and no deterioration.")
    rows = [{"Product":r.name, "Available kg":r.stock, "L/kg":r.volume*1000,
             "Cost KZT/kg":r.cost, "Price KZT/kg":r.price, "Cold":r.cold,
             **({"Unmet kg":r.demand,"Saleable %":100*r.saleable} if dest else {})}
            for r in items]
    edited = st.data_editor(pd.DataFrame(rows), hide_index=True, width="stretch",
        disabled=[k for k in rows[0] if k!="L/kg"], key=f"{key}-{source}-{dest}",
        column_config={"L/kg":st.column_config.NumberColumn(min_value=.001,required=True)})
    if not st.button("Optimize Loading", type="primary"):
        return
    items = [replace(r, volume=v/1000) for r,v in zip(items,edited["L/kg"])]
    lp, greedy = solve_load(items,weight,volume,truck["cooled"],objective)
    wu = 100*lp["kg"]/weight if weight else 0.
    cards([("Loaded kg",f'{lp["kg"]:,.2f}'),("Remaining kg",f'{lp["remaining"]:,.2f}'),
           ("Weight utilization",pct(wu/100)),("Occupied m³",f'{lp["volume"]:.4f}')])
    cards([("Volume utilization",pct(lp["utilization"]/100)),
           ("Contribution · KZT",f'{lp["contribution"]:,.2f}'),("LP runtime",f'{lp["ms"]:.3f} ms')])
    st.subheader("Cargo compartment")
    fig = go.Figure()
    detail = []
    for r,x in zip(items,lp["loads"]):
        detail.append({"Product":r.name,"Available kg":r.stock,"Loaded kg":x,
                       "Occupied m³":x*r.volume,"Remaining kg":max(0.,r.stock-x),
                       "Contribution KZT":x*r.margin})
        if x:
            fig.add_bar(y=["Cargo"],x=[x*r.volume],orientation="h",name=r.name,
                        hovertemplate="%{fullData.name} · "+f"{x:.2f} kg"+" · %{x:.5f} m³<extra></extra>")
    fig.add_bar(y=["Cargo"],x=[lp["free"]],orientation="h",name="Empty",
                marker_color="#dfe9e5",hovertemplate="Empty · %{x:.5f} m³<extra></extra>")
    fig.update_layout(barmode="stack",height=210,template="plotly_white",showlegend=True,
                      legend_orientation="h",legend_itemclick=False,legend_itemdoubleclick=False,
                      margin=dict(t=12,b=10,l=8,r=8),yaxis_visible=False,
                      xaxis=dict(range=[0,volume or 1],title="Cargo volume (m³)",mirror=True,showline=True))
    chart(fig)
    st.caption("Sections show volume shares only. Physical package placement is unverified.")
    table(detail)
    st.subheader("LP versus Greedy")
    st.caption("Both loads passed validation. Greedy takes the highest objective value per kg first.")
    table([{"Measure":label,"LP":lp[k],"Greedy":greedy[k],"LP − Greedy":lp[k]-greedy[k]}
           for k,label in [("kg","Loaded kg"),("utilization","Volume % (difference in points)"),
                           ("contribution","Contribution KZT"),("remaining","Remaining kg"),
                           ("free","Empty m³"),("ms","Runtime ms")]])


if "data" not in ss:
    install(generate())
    ss.result = compare(ss.data,ss.settings,ss.graph)
s,g,result = ss.data,ss.graph,ss.result
with st.sidebar:
    st.markdown("## 🌿 FreshRoute")
    st.caption("PERISHABLE LOGISTICS")
    page = st.radio("Workspace",pages,label_visibility="collapsed")
    st.divider()
    st.markdown("**Active scenario**")
    st.write(f'{s["profile"]} · Seed {s["seed"]}')
    st.caption(f'{len(g)} nodes · {g.number_of_edges()} directed roads')
    st.caption("Offline · Synthetic data · KZT")
st.markdown(f'<div class="kicker">DISPATCH WORKSPACE &nbsp; / &nbsp; 0{pages.index(page)+1}</div>',unsafe_allow_html=True)
st.title(page)
if "notice" in ss:
    st.success(ss.pop("notice"))
try:
    [dashboard,generator,locations,manage,optimize,results,loading][pages.index(page)]()
except (ValueError,TypeError,KeyError,OverflowError,AttributeError) as error:
    st.error(f"Check the input or scenario file. {error}")
