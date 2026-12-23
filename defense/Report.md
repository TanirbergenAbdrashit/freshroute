# FreshRoute: perishable food logistics
> Optimization and Algorithms  /  Final defense study  /  23 December 2026

## Which decision needs optimization?
FreshRoute helps a dispatcher decide which depot vehicles to send, which stores to serve and how much of each perishable product to carry. Distance affects fuel expense. Delivery time affects how much can be sold. A separate loading study asks how to fill one available truck when both payload and cargo space are scarce.
The central finding is that the value of optimization depends on the decision. In the archived Medium cases, a mixed-integer linear program (MILP) earned 4.41% more mean net profit than Greedy. In the new loading cases, a linear program (LP) increased mean product contribution by 13.87%. For occupied volume, Greedy reached the LP objective in every case. These comparisons use different objectives and different units of analysis.

## From the Endterm concept to the final system
PROJECT_CONCEPT.md specifies an Endterm prototype, baseline and preliminary results. MATHEMATICAL_MODEL.md records candidate equations. No dated Endterm code snapshot was supplied. The table distinguishes the documented starting point from verified final functionality. Only the seventh page is confirmed here as a later addition to the six-page application.

| Design question | Verified implementation |
|---|---|
| Reproducible map and data | Seeded offline generator, editable tables, directed roads and JSON replay |
| Route choice | Distance or time per leg, bidirectional query pairs and cost checks |
| Dispatch policy | Profit or service priority, validated baseline, solver bounds and gaps |
| Evaluation | Nine study families, saved results, automated tests and exports |
| Instructor extension | Independent loading LP, three objectives, Greedy and cargo view |

## Evidence and scope
The earlier archive contains 216 method rows across 108 paired settings and 7,272 search records. It repeats some base scenarios. This study reanalyzes those files without rerunning the dispatch suite. New evidence comprises 18 three-product loading cases, 12 scaling instances, a full test run and a Streamlit replay. All operational data are synthetic. Reported percentages compare means using the Greedy mean as denominator.
> Reading guide  /  Pages 2–3 explain the models. Pages 4–5 analyze archived evidence. Pages 6–7 present the new experiments. Page 8 covers verification and limits.

---

# Dispatch as a mixed-integer program
## Sets and preprocessing
Let i index depots, j stores, p products and v vehicles. Vehicle v starts at o(v) and has payload Q_v. S_ip is inventory in dispatched kg and D_jp is demand in saleable kg. Each store visit uses one precomputed outward and return path under the same routing criterion. Let d_vj be total km and t_vj loading plus outward travel plus unloading in hours.
Keep a trip only if both legs exist, d_vj meets the distance limit and t_vj plus return time meets the vehicle time limit. Product p has recommended duration L_p, hard limit H_p and hourly loss rate k_p. The saleable fraction a and round-trip expense C are
$$a_{vjp}=\max(0,1-k_p\max(0,t_{vj}-L_p)),\qquad C_{vj}=F_v+d_{vj}f_v b_v/100.$$
Here F is fixed KZT per trip, f is L/100 km and b is KZT/L. Keep triples E with compatible cooling, t_vj ≤ H_p, positive a, capacity, inventory and demand. Let T be the projection of E onto (v,j). Sums use eligible indices only. Excluded variables are zero.

## Variables and accounting
Binary y_vj activates one trip. Continuous x_vjp measures dispatched kg. With selling price r_jp per saleable kg and acquisition cost c_p per dispatched kg, define saleable kg Z, transportation expense K and net profit Π in KZT.
$$Z=\sum_E a_{vjp}x_{vjp},\quad K=\sum_T C_{vj}y_{vj},\quad \Pi=\sum_E(a_{vjp}r_{jp}-c_p)x_{vjp}-K.$$
## Common constraints
$$\sum_j y_{vj}\leq 1\quad(\forall v),\qquad \sum_p x_{vjp}\leq Q_v y_{vj}\quad(\forall (v,j)\in T).$$
$$\sum_{v:o(v)=i}\sum_j x_{vjp}\leq S_{ip}\quad(\forall i,p),\qquad \sum_v a_{vjp}x_{vjp}\leq D_{jp}\quad(\forall j,p).$$
$$0\leq x_{vjp}\leq U_{vjp}=\min(Q_v,S_{o(v)p},D_{jp}/a_{vjp}),\quad y_{vj}\in\{0,1\}.$$
If a budget B is set, K ≤ B. For at most 5,000 eligible triples the code also adds x_vjp ≤ U_vjp y_vj wherever U_vjp < Q_v. The shared payload constraint already forces zero cargo on inactive trips. The extra inequalities strengthen the continuous relaxation.
## Policy-specific objectives
Profit-first maximizes Π subject to Z ≥ s Σ_jp D_jp, with service share s in [0,1]. Service-first imposes Π ≥ the specified floor and maximizes Z. After a certified optimum Z*, it maximizes Π subject to the same constraints and Z ≥ max(0, Z* − 10⁻⁷ kg). Each stage has its own time limit. Precomputed a and C keep every expression linear.

---

# Independent truck loading
## A continuous two-resource model
Fix one vehicle, its assigned warehouse and optionally a store. Let W be the selected payload in kg, V the cargo space in m³, u_p the m³/kg, S'_p the available kg and D'_p the remaining saleable demand. The input can use the original balances or residuals after a feasible dispatch plan. The truck is assumed available for this separate calculation.
For each product, x_p is a continuous, nonnegative load in kg. When a destination is selected, use the same route eligibility, saleable fraction a_p and store price r_p as dispatch. Set x_p = 0 for incompatible cooling, excluded trips or products, and zero survival. For eligible products the constraints are
$$\sum_p x_p\leq W,\qquad \sum_p u_p x_p\leq V,\qquad 0\leq x_p\leq S'_p,\qquad a_p x_p\leq D'_p.$$
Without a destination, omit the demand bound, take a_p = 1 and use the unweighted mean selling price across all stores for that product. The user selects one objective.
$$\max\sum_p x_p\quad\mathrm{or}\quad\max\sum_p u_p x_p\quad\mathrm{or}\quad\max\sum_p (a_p r_p-c_p)x_p.$$
The third objective is expected product contribution before trip costs. Loss reduces revenue while acquisition applies to every loaded kg. Subtracting the value of spoiled goods again would charge twice. Weight or volume optimization can accept negative margins. There is no secondary contribution tie-break.
## What Greedy does
Both methods receive the same upper bounds. Greedy sorts by the objective coefficient per kg, skips nonpositive scores and takes the minimum of product bound, remaining kg and remaining m³ divided by u_p. Equal scores retain input order. PuLP builds the LP and single-threaded HiGHS must return Optimal. Each vector is then checked separately against stock, demand, eligibility and both capacities.
## Why the volume comparison ties
If Greedy fills V, it attains the physical upper bound. Otherwise, descending u_p already maximizes volume under the weight limit and product bounds. Exchanging any available higher-volume kg for a lower-volume kg in the load can only increase occupied volume. Thus the fractional solution is optimal for this objective. Equal volume can conceal different cargo and revenue.
For weight, every coefficient is one, so product order matters. Sorting by increasing u_p would give an optimal specialized weight baseline. The measured weight advantage is relative to the implemented order. For contribution, a high margin per kg may consume too much space.

---

# Road construction and search
> Previous experiments  /  outputs/searches.csv  /  Seeds 42, 43 and 44
## How the graph is built
Prim starts at the first location and maintains the nearest tree connection for each unseen node. Each step adds the cheapest crossing edge in Euclidean distance. The generator inserts both travel directions, then adds local nearest-neighbor streets with synthetic detours and speeds. The tree ensures reachability. It minimizes the Euclidean backbone length before detours, while dispatch uses the resulting directed network.
The dense distance matrix and Prim loop take quadratic space and time in the node count N. Sorting every distance row for nearby streets adds O(N² log N) time. The scenario validator caps the graph at 1,500 locations.
## Same cost criterion, different expansion order
Dijkstra removes the smallest known path cost g from a binary heap. A* orders by g + h. Both relax outgoing arcs, skip stale entries, store predecessor links and stop when the goal is removed. The expansion count includes the goal. Separate searches cover each direction for every depot and store.
For km, h is straight-line distance. For hours, h divides that distance by the highest road speed. Each edge is at least as long as its straight line and cannot exceed that speed. The triangle inequality therefore gives consistency. With M arcs, binary-heap search has a standard O((N + M) log N) bound here. A* can still explore much of the graph.
## Paired search measurements
| Size | Weight | Pairs | D nodes | A* nodes | D µs | A* µs |
|---|---|---|---|---|---|---|
| Small | km | 48 | 19.06 | 9.92 | 87.99 | 54.14 |
| Small | hours | 48 | 19.17 | 13.96 | 90.44 | 76.14 |
| Medium | km | 270 | 90.04 | 36.48 | 415.43 | 268.08 |
| Medium | hours | 270 | 89.23 | 57.19 | 443.50 | 313.27 |
| Large | km | 1,500 | 288.90 | 108.73 | 1,218.58 | 574.77 |
| Large | hours | 1,500 | 291.95 | 177.34 | 1,316.81 | 972.26 |
D denotes Dijkstra. Cells show means per directed query, excluding graph construction. All 3,636 pairs agreed on optimized cost within the code's absolute and relative tolerances of 10⁻⁹. Equal costs need not imply identical paths. On Large distance searches A* expanded 62.4% fewer nodes and reduced mean time by 52.8%. Its time heuristic gave smaller savings. The archived benchmark always ran Dijkstra first, so timing can include order effects.

---

# Fleet allocation and scalability
> Previous experiments  /  outputs/experiments.csv  /  Three seeds per setting
## How dispatch Greedy and MILP differ
Greedy repeatedly simulates each affordable trip for unused vehicles. Profit-first sorts products by margin then saleable fraction and ranks trips by net gain then saleable kg. Nonpositive margins can cover an unmet target. After meeting it, nonpositive trips are skipped. Service-first reverses both rankings and rejects loss-making trips that would breach the floor. Input order resolves remaining ties. Each choice consumes stock, demand, vehicle and budget until no candidate remains.
The MILP considers all eligible assignments jointly. A validated Greedy plan supplies a starting incumbent where available. HiGHS uses integer search with bounds to assess whether a better plan remains possible. The evaluator reconstructs road costs, shipment balances and policy compliance. Feasibility alone gives no proof of optimality.
## Profit-first scale study
Distance routing used Dijkstra, six minutes of loading and six minutes of unloading. The service minimum was zero, the budget unrestricted and each solve limited to ten seconds. Values below are mean net profit in KZT and mean demand fulfillment.

| Size | Nodes | Trips eligible | Greedy KZT | MILP KZT | Gain | Service G / M |
|---|---|---|---|---|---|---|
| Small | 36 | 16 | 222,810 | 231,484 | 3.89% | 76.68 / 77.48% |
| Medium | 168 | 225 | 1,631,400 | 1,703,310 | 4.41% | 63.99 / 66.05% |
| Large | 555 | 2,000 | 8,064,795 | 8,064,795 | 0.00% | 41.27 / 41.27% |

| Median seconds | Routing | Greedy | MILP | Full pair | Proven optimal |
|---|---|---|---|---|---|
| Small | 0.00132 | 0.000465 | 0.04675 | 0.05597 | 3 / 3 |
| Medium | 0.03239 | 0.00973 | 0.87238 | 0.96166 | 3 / 3 |
| Large | 0.59615 | 0.30960 | 11.16641 | 12.22885 | 0 / 3 |
Method times include validation. MILP excludes the earlier Greedy run. Model construction and validation can push elapsed time above the solver limit. All Large incumbents matched Greedy to cents at timeout. Solver gaps for seeds 42–44 were 6.81%, 8.14% and 4.26%. The gap measures uncertainty against a bound, separate from observed gain.
## When service matters
At an 80% service target on Small, Greedy passed in 0/3 cases and MILP in 2/3. At 90% and 100% the MILP proved all cases infeasible. With a zero profit floor, service-first MILP raised mean fulfillment from 77.48% to 81.13% while mean profit fell to 197,492 KZT and mean spoilage rose from 32.88 to 61.22 kg.

---

# New loading experiments
> New measurements  /  defense/measure.py  /  18 cases × 3 objectives
## Paired design
Each row uses Small seeds 42, 43 and 44 with original balances. A is the default. B halves cargo space. C uses the limited inventory profile. D selects ambient V3, leaving only apples eligible. E combines D1, high deterioration and tight space. F halves rated payload and permits 3 L per rated kg. All others use V1 without a destination unless indicated. Some factors vary together, so only controlled contrasts support a single-factor interpretation.
| Case | Scenario | Payload kg | Space m³ | Depot stock kg |
|---|---|---|---|---|
| A | Balanced | 350–700 | 0.700–1.400 | 979.44–1,224.53 |
| B | Tight space | 350–700 | 0.350–0.700 | 979.44–1,224.53 |
| C | Limited stock | 350–700 | 0.700–1.400 | 342.80–428.59 |
| D | Ambient truck | 350–500 | 0.700–1.000 | 979.44–1,224.53 |
| E | D1 with losses | 350–700 | 0.350–0.700 | 979.44–1,224.53 |
| F | Limited payload | 175–350 | 0.525–1.050 | 979.44–1,224.53 |
Stock is summed before eligibility checks. Product characteristics include 3, 2 and 1.2 L/kg, different margins, cooling requirements and time limits. In E, seed 42, yogurt had a saleable fraction of 0.86286 with demand of 131 saleable kg.
## Objective values by case
Each cell gives Greedy / LP means for that column's own optimization. The columns describe separate solves. Volume ties are shown once for both methods.
| Case | Weight kg | Volume m³ both | Contribution KZT |
|---|---|---|---|
| A | 320.94 / 466.67 | 0.9333 | 72,662 / 88,510 |
| B | 155.56 / 358.39 | 0.4667 | 35,790 / 62,668 |
| C | 333.46 / 355.46 | 0.7157 | 66,255 / 66,255 |
| D | 327.49 / 327.49 | 0.6550 | 53,310 / 53,310 |
| E | 161.99 / 253.38 | 0.4667 | 32,852 / 32,852 |
| F | 233.33 / 233.33 | 0.7000 | 47,137 / 47,137 |
| All 18 | 255.46 / 332.45 | 0.6562 | 51,334 / 58,455 |
LP improved weight in 10/18 cases (+30.14% across means) and contribution in 5/18 (+13.87%). All other outcomes tied within 10⁻⁷ objective units. Mean paired gains ± sample SD were 76.99 ± 85.86 kg and 7,121 ± 12,761 KZT. Tight space produced the largest mean contribution gain, 26,878 KZT. The dispersion and shared seeds limit generalization.

---

# One truck, two binding limits
> New measurements  /  Case A, seed 42  /  Maximize contribution
## Inputs and measured solution
Refrigerated V1 at W1 has 700 kg payload and 1.400 m³ space. With no destination, saleable fractions are one and each selling price is the mean across four stores. All products are eligible. Prices and acquisition costs below are KZT/kg.
| Product | Stock kg | L/kg | Cost | Price | Margin | Greedy kg | LP kg |
|---|---|---|---|---|---|---|---|
| Berries | 407.69 | 3.0 | 377 | 536.185 | 159.185 | 407.690 | 175.5067 |
| Apples | 305.11 | 2.0 | 282 | 433.175 | 151.175 | 88.465 | 305.1100 |
| Yogurt | 354.59 | 1.2 | 263 | 371.880 | 108.880 | 0 | 219.3833 |
Greedy takes all berries for 1,223.07 L. The remaining 176.93 L fits 88.465 kg of apples. The truck is full by volume with 203.845 kg of payload unused. Greedy earns 78,271.83 KZT. Apples yield 75.59 KZT/L and yogurt 90.73 KZT/L, compared with 53.06 KZT/L for berries.
## Reconstructing the LP optimum
Write b, a and y for kg of berries, apples and yogurt. Maximize 159.185b + 151.175a + 108.88y over nonnegative quantities bounded by the stock row for each product. The measured solution exhausts apples and both resources. Substituting a = 305.11 gives
$$b+y=394.89,\qquad 3b+1.2y=789.78,\qquad b=175.506666\ldots,\quad y=219.383333\ldots.$$
| LP balance | Loaded kg | Occupied L | Stock left kg | Contribution KZT |
|---|---|---|---|---|
| Berries | 175.5067 | 526.520 | 232.1833 | 27,938.03 |
| Apples | 305.1100 | 610.220 | 0.0000 | 46,125.00 |
| Yogurt | 219.3833 | 263.260 | 135.2067 | 23,886.46 |
| Total | 700.0000 | 1,400.000 | 367.3900 | 97,949.49 |
The LP adds 19,677.66 KZT (+25.14%). Both plans use all space. The LP uses 100% of payload versus 70.88% for Greedy. These amounts exclude transport.
## Independent upper bound
Value payload at λ = 75.343333… KZT/kg and space at μ = 27.947222… KZT/L, obtained by matching berry and yogurt margins. The apple margin exceeds λ + 2μ by δ = 19.937222… KZT/kg. Thus every feasible contribution is at most 700λ + 1,400μ + 305.11δ = 97,949.49 KZT rounded. The measured solution attains this bound.

---

# Runtime, verification and limits
> New measurements  /  Python 3.12.2, PuLP 3.3.0, HiGHS 1.12.0, Windows 10
## Loading runtime
Each configuration and objective received one warm-up followed by 21 measurements in shuffled job order with seed 42. Within a pair the application always solves LP first. The 54 main and 36 scaling jobs produced 1,890 timed pairs. Quality statistics count each case once. Times cover LP construction and solution or Greedy sorting and filling, excluding common setup, validation and rendering.
| Main objective | Greedy median ms | LP median ms | LP middle 50% ms |
|---|---|---|---|
| Weight | 0.0076 | 0.8471 | 0.7801–0.9337 |
| Volume | 0.0076 | 0.8300 | 0.7678–0.9284 |
| Contribution | 0.0077 | 0.8372 | 0.7815–0.9197 |

| Products | Greedy median ms | LP median ms | LP middle 50% ms |
|---|---|---|---|
| 8 | 0.0114 | 1.1731 | 1.0744–1.2617 |
| 32 | 0.0286 | 2.0595 | 1.9588–2.2051 |
| 128 | 0.1006 | 5.6578 | 5.4110–6.2648 |
| 512 | 0.3736 | 20.7426 | 19.7513–26.4495 |
Scaling pools three objectives and three seeds at each product count. Each generated instance has one depot, store, vehicle and junction, no destination selected and 2 L per rated kg. Greedy sorting costs O(P log P). LP has P continuous variables and two shared rows plus bounds. Dispatch adds up to one binary per vehicle-store pair and can require exponential search. Measured timings depend on the machine and do not establish asymptotic rates.
## Verification and next steps
At the time of the loading study the pytest suite passed 56/56 in 14.80 s, comprising 46 dispatch, seven loading and three Streamlit tests across all seven pages. A separate AppTest replay checked all three loading objectives and unchanged scenario and MILP state. The benchmark found stable objective values across repeats and no LP losses above tolerance. Validators check feasibility. Optimality relies on solver status or a separate bound.
Priorities are to calibrate synthetic loss and density coefficients, strengthen the weight baseline, add volume to fleet allocation and benchmark larger seed sets with randomized method order. One path per leg can suppress feasible alternatives. Multiple stops require sequencing and time-dependent freshness. The cargo graphic shows aggregate volume only. Physical placement, uncertainty and store-level fairness remain open problems.
> Evidence index  /  See the repository README for architecture, commands and the live demonstration scenario. Raw paired measurements and input tables accompany the report.
