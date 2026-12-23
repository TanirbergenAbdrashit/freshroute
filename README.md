# FreshRoute

FreshRoute — Perishable food transportation and truck loading optimization using graph algorithms, Linear Programming, and Mixed-Integer Linear Programming.

![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-1.51-FF4B4B?logo=streamlit&logoColor=white)
![PuLP](https://img.shields.io/badge/PuLP-3.3-00695C)
![HiGHS](https://img.shields.io/badge/HiGHS-1.12-00695C)
![Plotly](https://img.shields.io/badge/Plotly-6.4-3F4F75?logo=plotly&logoColor=white)

[Quick start](#installation) · [Measured results](#experimental-results) · [Full formulation and study](defense/Report.md) · [User guide](docs/usage.md)

## Overview

FreshRoute is an offline decision-support application for perishable deliveries. It combines directed road search, fleet allocation and an independent single-truck loading experiment in seven Streamlit pages. All business data are synthetic. Costs and revenue use Kazakhstani tenge (KZT).

**Try the default case.** Open Truck Loading Optimization, keep V1 at W1 with no destination, select Contribution and press Optimize Loading. Both plans fill 1.4 m³. The LP uses 203.845 kg more payload and earns 19,677.66 KZT more product contribution before transport.

![FreshRoute dashboard showing the seed 42 delivery network and store service](docs/images/dashboard.png)

## Business Problem

A warehouse pays for every kilogram dispatched. A store pays for the fraction that reaches it in saleable condition. A shorter route may save fuel but take longer. A truck can run out of space long before reaching its weight limit. FreshRoute lets a planner examine these trade-offs using a common set of inputs.

## Project Objectives

- Measure how route selection affects travel time, deterioration and delivery economics.
- Compare rapid allocation heuristics with a mathematical optimizer under the same constraints.
- Quantify the effects of weight, space, stock and refrigeration on a single truck.
- Make scenarios reproducible and expose feasibility, runtime and solver uncertainty.

## Key Features

- Seeded scenarios, editable fleet and market tables, interactive maps and JSON restoration.
- Profit-first and service-first dispatch with optional trip budget and independent plan validation.
- Per-product loading plans with editable bulk volumes, original or remaining balances and a schematic cargo chart.
- Paired experiments, solver diagnostics, manifests and CSV/JSON downloads. No API keys or online map tiles are required.

## Application Pages

| Page | Main decision or output |
|---|---|
| Dashboard | Inspect profit, spoilage, fuel, routes and fulfillment |
| Scenario Generator | Configure seed, scale and operating profile or restore a snapshot |
| Network and Locations | Edit locations and inspect outbound and return routes |
| Data Management | Maintain products, vehicles, inventory and demand |
| Optimization | Set routing criterion, policy, service, budget and solver time |
| Results and Experiments | Compare allocations, benchmark search, vary inputs and export a ZIP |
| Truck Loading Optimization | Compare LP and Greedy for a single truck without changing dispatch |

## System Architecture

~~~mermaid
flowchart TD
    UI["Streamlit session"] --> S["Seeded scenario and edited tables"]
    S --> G["Prim backbone and directed local roads"]
    G --> R["Dijkstra or A* per leg"]
    S --> P["Trip eligibility, costs and saleable shares"]
    R --> P
    P --> H["Dispatch Greedy"]
    P --> M["PuLP and HiGHS MILP"]
    H -. validated start .-> M
    H --> V["Recompute feasibility and accounting"]
    M --> V
    V --> E["Maps, comparisons and CSV / JSON exports"]
    S --> L["Single-truck LP and Greedy"]
    V -. optional remaining balances .-> L
    P -. selected destination .-> L
    L --> C["Validate both loads and display volume shares"]
~~~

## Algorithms and Optimization Methods

| Method | Implementation | Interpretation |
|---|---|---|
| Prim | Grow a minimum spanning tree over Euclidean coordinates using nearest crossing edges. Insert both directions, then add local streets. | The backbone ensures connectivity. Road detours and speeds are generated afterward. |
| Dijkstra | Use a binary heap, relax directed edges, skip stale entries and reconstruct the path from predecessors. | Minimize km or hours independently on each leg. |
| A* | Prioritize accumulated cost plus straight-line distance, divided by maximum speed for time searches. | Both lower bounds are consistent on the generated network. |
| Dispatch Greedy | Simulate affordable trips for unused vehicles. Rank products by margin then survival, and trips by net gain then saleable kg. Service-first reverses these priorities. | Commit one trip at a time, updating all balances. A missed service target is inconclusive about feasibility. |
| Dispatch MILP | Choose binary trips and continuous shipment quantities jointly. Supply a validated Greedy start to single-threaded HiGHS when available. | Inspect incumbent, bound and gap for each solver stage. |
| Loading Greedy | Sort by objective coefficient per kg, retaining input order on ties. Take as much as both capacities and product bounds allow. | Skip nonpositive scores. Weight ties make the baseline order-sensitive. |
| Loading LP | Optimize continuous kg over product bounds and two shared capacities. Check LP and Greedy independently. | The selected truck is assumed available. This exercise never books another trip. |

## Mathematical Formulation

### Fleet dispatch

Vehicle $v$ starts at depot $o(v)$ and can visit at most one store $j$. Product $p$ has acquisition cost $c_p$, price $r_{jp}$, recommended duration $L_p$ and loss slope $k_p$. Delivery time $t_{vj}$ includes loading, outbound travel and unloading. Return travel counts toward vehicle limits. Round-trip distance is $d_{vj}$.

$$
a_{vjp}=\max(0,1-k_p\max(0,t_{vj}-L_p)),\qquad
C_{vj}=F_v+d_{vj}f_v b_v/100
$$

Here $a$ is the saleable share and $C$ includes a fixed charge $F$, consumption $f$ in L/100 km and fuel price $b$ in KZT/L. Preprocessing excludes missing routes, exceeded vehicle limits, incompatible refrigeration, expired products and total loss. Only eligible indices appear below.

Let $y_{vj}\in\{0,1\}$ activate a trip and $x_{vjp}\ge 0$ be dispatched kg. With stock $S$, demand $D$ and payload $Q$, define profit and saleable delivery as

$$
\Pi=\sum_{v,j,p}(a_{vjp}r_{jp}-c_p)x_{vjp}-\sum_{v,j} C_{vj}y_{vj},
\qquad Z=\sum_{v,j,p} a_{vjp}x_{vjp}.
$$

$$
\sum_j y_{vj}\le 1,\qquad \sum_p x_{vjp}\le Q_v y_{vj}
$$

$$
\sum_{v:o(v)=i}\sum_j x_{vjp}\le S_{ip},\qquad
\sum_v a_{vjp}x_{vjp}\le D_{jp}.
$$

An optional budget enforces $\sum_{v,j}C_{vj}y_{vj}\le B$. Profit-first maximizes $\Pi$ with $Z\ge s\sum_{j,p}D_{jp}$. Service-first maximizes $Z$ subject to a profit floor, then maximizes profit while retaining the certified best service within $10^{-7}$ kg. Acquisition already covers spoiled goods. Charging spoilage again would double count the loss.

### Single-truck loading

Fix a truck, depot and optional store. Let $x_p$ denote loaded kg, $u_p$ cargo m³/kg, $W$ the weight limit and $V$ the volume limit. Select one objective per run.

$$
\max \sum_p x_p \qquad\text{or}\qquad
\max \sum_p u_p x_p \qquad\text{or}\qquad
\max \sum_p (a_p r_p-c_p)x_p.
$$

$$
\sum_p x_p\le W,\qquad \sum_p u_p x_p\le V,\qquad
0\le x_p\le S'_p,\qquad a_p x_p\le D'_p.
$$

Use original or residual stock and demand. Ineligible loads are zero. Without a store, omit demand limits, set $a_p=1$ and average each product's price over stores. The LP reports product contribution before transport. The fleet MILP accounts for trip expense and shared stock across vehicles but has no cargo-volume constraint. Never add these two objective values together.

## Synthetic Data Generation

[Scenario generation](dispatch/scenario.py) uses separate NumPy random streams for geography, products, fleet and markets. Road construction uses a seed-derived stream. Profiles cover balanced operations, high demand, limited stock or capacity, expensive fuel, faster deterioration and remote stores.

| Preset | Depots | Stores | Products | Vehicles | Junctions |
|---|---:|---:|---:|---:|---:|
| Small | 2 | 4 | 3 | 4 | 30 |
| Medium | 3 | 15 | 5 | 15 | 150 |
| Large | 5 | 50 | 8 | 40 | 500 |

The loading page assumes 2 L of cargo space per kg of rated payload. Product bulk volumes cycle through 3, 2 and 1.2 L/kg. These editable assumptions stay local to the loading simulation.

## Experimental Results

### Earlier dispatch and routing archive

The [fleet study](outputs/experiments.csv) used seeds 42–44, a ten-second limit per stage and Dijkstra distance routing for the scale comparison. Profit values are means, times are median allocation and validation durations. MILP timing excludes computing the preceding Greedy start.

| Scale | Greedy KZT | MILP KZT | Gain | Greedy / MILP seconds | Proven optimal |
|---|---:|---:|---:|---:|---:|
| Small | 222,810 | 231,484 | 3.89% | 0.000465 / 0.04675 | 3/3 |
| Medium | 1,631,400 | 1,703,310 | 4.41% | 0.00973 / 0.87238 | 3/3 |
| Large | 8,064,795 | 8,064,795 | 0.00% | 0.30960 / 11.16641 | 0/3 |

All Large solves timed out with feasible plans matching Greedy. The reported gaps ranged from 4.26% to 8.14%. Construction and validation can take total time above the solver limit.

![Median allocation and validation time by graph size on a logarithmic scale](outputs/runtime.png)

[Search measurements](outputs/searches.csv) agreed on optimized cost in all 3,636 directed pairs across km and time objectives. Distance-query means follow. Expansion counts include the goal.

| Size | Dijkstra nodes | A* nodes | Dijkstra µs | A* µs |
|---|---:|---:|---:|---:|
| Small | 19.06 | 9.92 | 87.99 | 54.14 |
| Medium | 90.04 | 36.48 | 415.43 | 268.08 |
| Large | 288.90 | 108.73 | 1,218.58 | 574.77 |

### Later truck loading study

[Paired measurements](defense/paired.csv) cover six configurations and three seeds with varying stock, volume, cooling, deterioration and capacity. Each objective was solved separately. Relative improvements compare the means over 18 cases.

![Mean results for three loading objectives](docs/images/loading-study.png)

| Objective | Greedy mean | LP mean | Improvement | LP wins |
|---|---:|---:|---:|---:|
| Weight | 255.46 kg | 332.45 kg | 30.14% | 10/18 |
| Volume | 0.6562 m³ | 0.6562 m³ | 0.00% | 0/18 |
| Contribution | 51,334 KZT | 58,455 KZT | 13.87% | 5/18 |

Descending litres per kg already maximizes volume with divisible goods and these bounds. For weight, the current baseline uses input order. Sorting by ascending litres per kg would strengthen it. With 8 to 512 products the measured LP median increased from 1.17 to 20.74 ms. Timings exclude shared preparation, validation and rendering. The [full study](defense/Report.md) gives dispersion, timing methodology and a worked upper bound.

## Improvements Since Endterm

The confirmed extension to the six-page prototype is the independent loading workspace. It adds volume limits, three LP objectives, optional residual demand, a Greedy comparison, cargo visualization and dedicated tests. The final system also includes paired routing experiments, scenario replay and solver diagnostics. No dated Endterm snapshot establishes when each earlier capability was introduced.

## Screenshots

The dashboard above and the loading result below were captured from the running application with Small, Balanced, seed 42. The colored bar shows volume shares. It cannot establish physical package placement.

![V1 loading result with 700 kg of cargo and 97,949.49 KZT contribution](docs/images/loading.png)

## Technology Stack

Python 3.12 · Streamlit · NumPy · pandas · NetworkX · Plotly · Matplotlib · PuLP · HiGHS through highspy · pytest. [Pinned dependencies](requirements.txt) include the native solver binding.

## Project Structure

~~~text
app.py                     Streamlit entry point and in-memory ZIP export
dispatch/
  scenario.py              Seeded generator, validation and Prim
  routing.py               Dijkstra, A* and search benchmarks
  business.py              Eligibility, deterioration and reconciliation
  optimization.py          Fleet Greedy, MILP and solver diagnostics
  loading.py               Single-truck Greedy, LP and validation
  charts.py                Network, service and comparison figures
  experiments.py           Dispatch studies and route measurements
tests/                     Algorithms, models, UI and download checks
outputs/                   Reference fleet and routing data
defense/                   Loading study, input data, measurements and replay
docs/                      User guide, screenshots and chart source
.streamlit/config.toml     Theme and server settings
.github/workflows/         Ubuntu verification
~~~

## Installation

From the repository root, create a fresh Python 3.12 environment. Installation requires package access. The app works offline afterward.

**Windows PowerShell**

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip check
~~~

**Linux or macOS**

~~~bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
~~~

## Running Locally

~~~bash
python -m streamlit run app.py --server.address 127.0.0.1
~~~

Open [localhost](http://127.0.0.1:8501). Save a ZIP from Results and Experiments before closing a session. Restore its scenario.json from Scenario Generator. For detailed instructions see [the user guide](docs/usage.md).

## Running Tests

~~~bash
python -m pytest -q
python -m defense.check_demo
~~~

The local clean-environment verification passed 57 tests, including seven-page navigation, route checks against NetworkX, loading constraints and ZIP contents. The earlier study recorded 56 tests before the export test was added. The additional demo replay checks all loading objectives and preservation of the dispatch plan.

## Reproducing Experiments

~~~bash
python -m dispatch.experiments --seeds 42 43 44 --seconds 10 --out replays/dispatch
python -m defense.reproduce
python docs/plot_loading.py
~~~

The first command reruns all nine dispatch studies. The second reaggregates the original fleet and search files, reruns the loading benchmark in replays/loading and compares inputs and 180 objective values against the reference. The chart command redraws the README figure from the reference pairs. Loading uses one warm-up and 21 recorded repetitions per job, with a fixed shuffle seed. Repetitions measure runtime, not independent scenarios. Time-limited incumbents and wall times may vary by machine.

## Online Deployment

Use [Streamlit Community Cloud](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy). Connect GitHub, choose Create app, select the repository, branch **main** and entry point **app.py**. Choose **Python 3.12** in Advanced settings. Leave secrets empty. Deploy and inspect the build logs.

Start with Small and the default ten-second solver limit. Each service-first stage has its own limit. Use local runs for large sweeps. Verify the seven pages, the default V1 result and a downloaded ZIP before sharing a deployment link.

## Limitations

- Synthetic travel times, prices and loss curves have no field calibration.
- One round trip per vehicle, one store per trip and one selected path per leg restrict the feasible set.
- Aggregate service can hide uneven store coverage. A time limit may leave unresolved optimality.
- Dense graph geometry uses quadratic memory. The validator caps scenarios at 1,500 road nodes.
- The loading experiment assumes divisible products and a newly available truck. It does not enforce axle loads, stacking or prior schedule usage.

## Future Improvements

Calibrate loss rates and bulk volumes, compare a stronger weight heuristic, integrate volume into dispatch, evaluate multiple distance–time path alternatives, and study store-level service requirements and multi-stop schedules.

## Team Members

- Tanirbergen Abdrashit
- Amir Beisenbaev
- Bereke Absattar
- Bexultan Zharmukhanbet

## Academic Context and AI Assistance

**Kazakh-British Technical University** · MSc Data Science · Optimization and Algorithms

Academic project on perishable food transportation and truck loading. AI assistance supported implementation of the loading extension, test development, benchmark execution, documentation and repository preparation. The linked code and measured outputs allow independent verification. The performance figures describe synthetic scenarios and do not measure savings in commercial operations.
