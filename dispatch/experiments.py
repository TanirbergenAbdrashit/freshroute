"""Run paired experiments offline with python -m dispatch.experiments."""
import argparse
from copy import deepcopy
from dataclasses import asdict, replace
import hashlib
import json
from pathlib import Path
import platform
from importlib.metadata import version

import pandas as pd

from .optimization import Settings, compare, summary
from .routing import benchmark
from .scenario import generate, network, SIZES, PROFILES

FACTORS = {"Fuel price": ("vehicles","fuel_price"), "Deterioration": ("products","loss_per_h"),
           "Capacity": ("vehicles","capacity"), "Demand": ("demand","kg")}
STUDIES = list(FACTORS)+["Service target","Routing","Policy","Scale","Profiles"]


def cases(s, cfg, study):
    if study in FACTORS:
        table, key = FACTORS[study]
        for f in (.5, 1., 1.5, 2.):
            trial = deepcopy(s)
            for r in trial[table]:
                r[key] *= f
            yield f"{f:g}x", trial, cfg
    elif study == "Service target":
        for target in (0.,.5,.7,.8,.9,1.):
            yield f"{target:.0%}", s, replace(cfg,service=target,policy="Profit-first")
    elif study == "Routing":
        for weight in ("km","hours"):
            yield weight, s, replace(cfg,weight=weight)
    elif study == "Policy":
        for policy in ("Profit-first","Service-first"):
            yield policy, s, replace(cfg,policy=policy)
    elif study == "Scale":
        for name in SIZES:
            yield name,generate(s["seed"],name),cfg
    elif study == "Profiles":
        for name in PROFILES:
            yield name,generate(s["seed"],profile=name),cfg
    else:
        raise ValueError("Unknown experiment")


def study_rows(s, cfg, study):
    for label,data,settings in cases(s,cfg,study):
        result = compare(data,settings)
        fingerprint = hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()[:16]
        for row in summary(result):
            method = result["methods"][row["method"]]
            yield dict(study=study,case=label,seed=data["seed"],scenario=fingerprint,
                       nodes=sum(len(data[k]) for k in ("warehouses","destinations","junctions")),
                       routing_s=result["routing_s"], preprocessing_s=result["preprocessing_s"],
                       total_pair_s=result["total_s"],options=result["options"],
                       **{f"cfg_{k}":v for k,v in asdict(settings).items()},
                       stages=json.dumps(method["stages"]),errors=", ".join(method["errors"]),**row)


def run(seeds, seconds, folder):
    from matplotlib.figure import Figure
    folder.mkdir(exist_ok=True,parents=True)
    cfg = Settings(seconds=seconds)
    meta = dict(platform=platform.platform(),python=platform.python_version(),
                packages={k:version(k) for k in ("pulp","highspy","networkx","pandas","numpy")},
                seeds=seeds, settings=asdict(cfg))
    (folder/"environment.json").write_text(json.dumps(meta,indent=2),encoding="utf8")
    rows, routes = [], []
    for seed in seeds:
        s = generate(seed)
        for name in SIZES:
            sample = generate(seed,name)
            routes.extend(dict(seed=seed,size=name,**r) for r in benchmark(sample,network(sample)))
        for study in STUDIES:
            print(seed,study,flush=True)
            rows.extend(study_rows(s,cfg,study))
    df = pd.DataFrame(rows)
    df.to_csv(folder/"experiments.csv",index=False)
    df.to_json(folder/"experiments.json",orient="records",indent=2)
    pd.DataFrame(routes).to_csv(folder/"searches.csv",index=False)
    df.groupby(["study","case","method"])[["feasible","profit","fulfillment","seconds"]].agg(
        ["count","mean","std","median"]).to_csv(folder/"summary.csv")
    fig = Figure(figsize=(9,4),layout="constrained")
    ax = fig.subplots()
    for method, group in df[df.study=="Scale"].groupby("method"):
        times = group.groupby("nodes").seconds.median()
        ax.plot(times.index,times,marker="o",label=method)
    ax.set(xlabel="Network nodes",ylabel="Median allocation and validation time (s)",
           title="Runtime across generated problem sizes",yscale="log")
    ax.legend()
    fig.savefig(folder/"runtime.png",dpi=140)
    print(df.groupby(["method","status"]).size())
    if df.status.isin(["Validation failed","Execution error"]).any():
        raise RuntimeError("Inspect errors in experiments.csv")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds",nargs="+",type=int,default=[42,43,44])
    parser.add_argument("--seconds",type=float,default=10)
    parser.add_argument("--out",type=Path,default=Path("outputs"))
    args = parser.parse_args()
    run(args.seeds,args.seconds,args.out)
