# FreshRoute

**Optimization of Perishable Food Transportation — Minimizing Logistics Costs and Product Spoilage**

FreshRoute is an offline, single-dispatch decision support application. It creates synthetic depots, stores, roads, inventories, prices and fleets, computes directed routes, and compares a greedy plan with a PuLP model solved by HiGHS. Monetary values use KZT. All data and deterioration curves are illustrative. They do not represent company observations, actual local roads or food safety limits.

## Install and run

Use 64-bit Python 3.12. Run commands from the directory containing `app.py`. The virtual environment in the working copy is machine-specific. Recreate it after moving the project. Only installation needs package-index access.

### Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --use-feature=truststore -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1
```

On systems with an up-to-date pip the system certificate store is normally used automatically and the explicit truststore option can be omitted. If pip cannot validate certificates, check the local trust store and organizational proxy settings.

### Linux or macOS

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip check
.venv/bin/python -m pytest -q
.venv/bin/python -m streamlit run app.py --server.address 127.0.0.1
```

Open [the local application](http://127.0.0.1:8501). Stop a foreground server with Ctrl+C. For a busy port, append `--server.port 8502` and open that port. Use the same Python interpreter for pip, tests and Streamlit. The commands above bind Streamlit to loopback. Usage reporting is disabled. It uses locally bundled plotting libraries and no tiles, external routes, data feeds, API keys or database.

## Working with a scenario

1. **Dashboard** opens with an actual comparison on Small, seed 42. Hover over nodes, zoom into routes and inspect service by destination.
2. **Scenario Generator** creates a replacement scenario with editable counts, street density, extent, seed and operating profile. Save a JSON snapshot before replacing a scenario or closing the session. Restore the file to recover tables and applied settings. Road edges are regenerated deterministically from ordered coordinates, seed and neighbor count.
3. **Network and Locations** compares the two legs of a route. Choose the search method and objective, enable road arrows and inspect speed tooltips. Use the blank row or the table controls to add a location. Select rows and delete to remove them. Give each object a unique stable ID using letters, digits, hyphens or underscores. Supply distinct Cartesian coordinates in km. Save each edited table. Road geometry is rebuilt when locations change.
4. **Data Management** edits products, vehicles, inventory and demand. Use the same controls to add or remove products and vehicles. Reassign vehicles before removing their depot. A changed ID counts as deletion and insertion. Retiring locations or products removes associated inventory or demand rows. New pairs start at zero, including selling price. Keep at least one row per entity table. Zero quantities and zero vehicle capacity are allowed. Invalid changes leave the last saved scenario intact.
5. **Optimization** applies settings when you press **Run Greedy & MILP**. The target applies to profit-first only. The profit floor applies to service-first only. A blank transportation budget means no limit. A zero budget is binding. Settings in the last-run details identify the inputs behind displayed results.
6. **Results and Experiments** provides vehicle filters, paths, manifests, balances, comparison charts and routing benchmarks. Sensitivity runs use the last applied settings. Scale and Profiles generate new preset instances with the active seed. Export downloads a ZIP with input CSVs, roads, JSON snapshot, available manifests, solver stages and experiment outputs. Unvalidated solutions are excluded from performance comparisons.

Saved data edits clear previous results. Unsaved changes inside a form do not update calculations. Browser sessions are independent and temporary. Save downloads locally for continued use.

## Model and units

Each vehicle starts at its assigned warehouse, can visit at most one store and returns empty. Products share capacity by dispatched kg. Any pair of products meeting the vehicle's cooling requirements can travel together. Multiple vehicles can supply a store. The horizon excludes replenishment, multistop tours, future inventory value, packing units, temperature physics and real traffic.

- `dispatch/scenario.py` uses independent NumPy streams for locations, products, fleet and market. A Euclidean spanning tree with both directions ensures connectivity. Nearest-neighbor streets add directional alternatives. Edge lengths include synthetic detours. Travel hours equal km divided by positive km/h. The dense geometry computation uses quadratic memory and is capped at 1,500 nodes.
- `dispatch/routing.py` implements priority-queue Dijkstra and A* in a shared search routine. A* uses Euclidean km or that distance divided by maximum road speed. The triangle inequality and minimum edge lengths make both estimates consistent. The expansion count includes the goal and excludes stale heap entries. Every warehouse/store pair has separate outbound and return searches. All vehicles at a depot reuse these results for a run. Equal-cost paths can differ on the other metric.
- `dispatch/business.py` excludes missing legs, excessive round-trip distance or time, incompatible refrigeration, and excessive delivery duration. Handling times enter the interface in minutes and are stored in hours. Delivery time includes loading, outbound travel and unloading. Vehicle time also includes the return leg. For an eligible delivery at time t, the saleable fraction is max(0, 1 − loss_per_h × max(0, t − recommended_h)). Equality at the hard limit is allowed. Complete loss is excluded as dominated.
- Fuel liters equal round-trip km × L/100 km ÷ 100. The trip expense is liters × fuel price plus one fixed non-fuel expense. The optional budget covers those two items only. Revenue is saleable kg × destination price. Replacement acquisition expense is charged on every dispatched kg. Profit subtracts acquisition and transportation expenses once. Spoiled kg equal dispatched minus saleable kg. Unused stock receives no charge or salvage value.
- Binary activation selects trips. Nonnegative continuous product loads obey warehouse stock, shared vehicle capacity and destination saleable demand. Each vehicle selects at most one store. Precomputed route-specific coefficients keep the model linear. Above 5,000 feasible shipment variables the model omits redundant per-product activation inequalities while retaining individual bounds, shared capacity and binary trip activation. Optimality applies only to the selected routing policy and its precomputed paths.
- Profit-first maximizes net profit subject to the requested aggregate fraction of demand. Service-first maximizes saleable kg subject to the profit floor, then maximizes profit with a 0.0000001 kg allowance on the established optimum. Stage two requires an optimal first stage. Each stage gets its own time limit. Equal service across destinations is not guaranteed.
- Greedy ranks products by contribution per dispatched kg for profit-first and saleable fraction for service-first. Trip candidates compete on net gain or saleable volume respectively, using the other measure as a tie-break. Input order resolves remaining ties. Nonpositive margins can help meet a target. The heuristic can miss feasible targets. A greedy failure establishes no infeasibility proof.
- The MILP uses a validated greedy plan as a starting incumbent when available. The raw HiGHS objective, upper bound and relative gap refer to the stage shown. Unavailable gaps are blank. A gap of 0.1 means 10%. Time limits can leave a feasible incumbent or no plan. Empty activations are removed and their saved expense is recorded separately. A time-limited result can equal the greedy start. Do not interpret it as a proof of optimality.
- The independent evaluator reconstructs routes from road edges and recomputes physical loads, revenue, expenses, eligibility, balances and policy compliance. It checks load and service violations to 0.000001 kg and the profit floor to 0.0001 KZT. Utilization uses selected vehicle capacity. Ratios with zero denominators are undefined.

## Reproduce the experiments

```powershell
.\.venv\Scripts\python.exe -m dispatch.experiments --seeds 42 43 44 --seconds 10 --out replays/dispatch
```

On other systems use `.venv/bin/python`. Choose a new output directory to keep an earlier run. The command records environment metadata, paired case results in CSV and JSON, grouped summaries, per-path search measurements and a Matplotlib runtime figure. It fails if an execution or validation error is detected.

| Preset | Warehouses | Stores | Products | Vehicles | Junctions |
|---|---:|---:|---:|---:|---:|
| Small | 2 | 4 | 3 | 4 | 30 |
| Medium | 3 | 15 | 5 | 15 | 150 |
| Large | 5 | 50 | 8 | 40 | 500 |

The suite varies fuel price, loss rate, capacity, demand, service threshold, routing, objective, scale and operating profile. It measures Dijkstra and A* on the same ordered pairs with each weight. Allocation rows are paired by seed, study, case, settings and scenario fingerprint. Repeated base configurations in different studies are intentional. Report feasibility alongside metrics. Averages of objective values exclude failed runs.

`seconds` measures each allocation method with its validation. MILP timing excludes computing the preceding greedy start. `total_pair_s` covers the combined run including shared preprocessing. Solver limits exclude model construction and validation. Search timings exclude graph generation and visualization. Timing depends on machine load. Seeded inputs are reproducible while solver incumbents under a time limit can vary.

## Verification

Run `python -m pytest -q` inside the environment. Tests cover generator replay, reversible edits, input errors, graph connectivity, NetworkX cost agreement, asymmetric paths, known accounting values, hard limits, infeasibility, service tie-breaking, shared load constraints, malformed plans, sensitivity properties and Streamlit interactions. The small hand-checked case has 80 saleable kg, 5,000 KZT profit on the shortest route and 6,940 KZT on the fastest route.

The original `PROJECT_CONCEPT.md` and `MATHEMATICAL_MODEL.md` are preserved for context. The integrated system uses the later synthetic-only scope. This implementation was AI-generated. Follow course authorization and disclosure requirements before using it for assessed work.

## Truck Loading Optimization (page 7)

Run the Streamlit command above and choose **Truck Loading Optimization**. Select original stock and demand or the remaining balances after a feasible Greedy or MILP plan. Choose a vehicle (its depot is fixed), optionally select a store, adjust the weight limit, cargo volume and product litres per kg, choose an objective and click **Optimize Loading**. Repeat after edits. This independent what-if run assumes the vehicle is available for a fresh trip. It never reserves stock, schedules trips or changes dispatch results.

Volume data lives in the loading view so existing JSON files remain compatible. Synthetic truck space defaults to 2 L per kg of rated payload. Product bulk volumes cycle through 3, 2 and 1.2 L/kg in scenario order. Divide by 1,000 for cubic metres per kg. The stacked compartment shows volume shares only. It cannot determine package placement or stacking feasibility.

For each product p, continuous x_p is loaded kg, v_p is m³/kg, a_p is the saleable fraction, and c_p and r_p are acquisition and selling prices in KZT/kg. PuLP and HiGHS maximize one of

- Weight Σ x_p
- Volume Σ v_p x_p
- Expected product contribution Σ (a_p r_p − c_p) x_p

Subject to Σ x_p ≤ payload, Σ v_p x_p ≤ cargo space and 0 ≤ x_p ≤ available depot stock. Incompatible refrigerated goods have x_p = 0. With a store, a_p x_p ≤ unmet demand. Dispatch route settings, handling times, trip limits and freshness rules apply. Excluded goods and total losses have zero load. Without a store, a_p = 1, prices are arithmetic means across stores and demand is uncapped.

Acquisition applies to all loaded kg. Deterioration reduces revenue once. Contribution excludes fixed and fuel expenses, which dispatch accounts for at trip level. Weight and volume objectives can accept negative margins. Greedy fills in descending objective value per kg, skipping nonpositive scores and breaking ties in product order. Both loads undergo separate feasibility checks. Timings include model construction and solving or greedy sorting and filling, excluding shared preparation, validation and rendering.
