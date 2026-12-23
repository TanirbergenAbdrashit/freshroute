# Mathematical Model — Design Notes
## Perishable Food Transportation Optimization

**Status:** Candidate formulation for discussion and independent derivation by the team. No code, solved instance, measured result or optimality claim is supplied. All illustrative parameters must be validated or labeled synthetic.

## 1. Modeling scope
Consider multiple origins, destinations, products and vehicles. Each vehicle belongs to one origin and can make at most one round trip to a single destination in the planning horizon. Products may share a trip if compatible. Decisions include which trips to operate and shipment quantities. This restricted transportation/allocation problem is not a general multi-stop VRP.

## 2. Road network
Represent roads by a directed weighted graph G=(N,E), where nodes are road junctions and edges have nonnegative length and traversal time. Snap origin and destination coordinates to valid graph nodes and document snapping distances. Use Dijkstra to find shortest-distance outbound and return paths separately; one-way roads may produce different distances. Estimate travel time by summing edge times along the selected paths. If time rather than distance is optimized, use time weights consistently and label that scenario separately. A* is a comparison method with an admissible straight-line distance heuristic for distance weights, or zero heuristic if admissibility cannot be established. Compare path cost rather than requiring identical paths when ties exist.

Questions to resolve: graph coverage, edge weight units, speeds where missing, handling disconnected nodes, and caching. Dijkstra with a binary heap has O((|N|+|E|) log |N|) time; A* performance depends on the heuristic and graph.

## 3. Candidate notation
| Symbol | Meaning |
|---|---|
| i in I | origin |
| j in J | destination |
| p in P | product |
| v in V | vehicle with fixed origin o(v) |
| S_ip | available stock (kg) |
| D_jp | demand for saleable product (kg) |
| c_p, r_jp | cost per dispatched kg, revenue per saleable kg (KZT/kg) |
| Q_v | vehicle capacity (kg) |
| f_v, b_v | fuel consumption (L/100 km), fuel price (KZT/L) |
| F_v | fixed non-fuel cost per trip (KZT) |
| d_vj | round-trip route distance (km) |
| t_vj | outbound time including assumed handling until delivery (h) |
| T_vj | total trip duration including return and handling (h) |
| L_p, H_p | recommended delivery duration and hard limit (h) |
| k_p | assumed deterioration slope per hour after L_p |
| a_vjp | estimated fraction saleable at delivery, between zero and one |
| x_vjp | candidate nonnegative dispatched quantity (kg) |
| y_vj | candidate binary trip selection |

Quantities may be continuous when products are measured in kg. If indivisible units or packages are introduced, reconsider variable domains and conversion factors.

## 4. Component calculations
Fuel used for a trip: round-trip distance × fuel consumption / 100.
Fuel cost: fuel used × fuel price. Add fixed trip operating cost once, not once per product.
A simple candidate deterioration assumption is a bounded, piecewise-linear loss fraction: zero loss until a recommended time, then a configurable increase with elapsed time, capped at 100%. A hard maximum delivery time excludes incompatible trips regardless of estimated loss. This is a scenario assumption, not an empirically validated spoilage or food safety model. Compute the saleable fraction in advance for each feasible product-trip pair so that it remains a constant in a linear model. A model with variable routes or temperatures would require reconsidering this assumption.

Accounting relationships to derive and check:
- Saleable quantity = dispatched quantity × saleable fraction.
- Spoiled quantity = dispatched quantity minus saleable quantity.
- Revenue = saleable quantity × destination selling price, aggregated over shipments.
- Product expense = dispatched quantity × product acquisition cost.
- Transport expense = fuel expense plus fixed trip expense, counted once per selected trip.
- Net profit = revenue − product expense − transport expense.
- Spoilage value may be reported separately as spoiled quantity × acquisition cost; do not subtract it again from net profit, since the full dispatched product cost was already charged.

## 5. Objectives and trade-offs
Primary candidate: maximize net profit. Secondary candidate: maximize saleable delivered volume (not dispatched volume, which could reward waste). Demand fulfillment is saleable quantity divided by total demand when total demand is positive.

Discuss two alternative policies:
- Profit-first: maximize net profit subject to a minimum service level selected for the scenario.
- Service-first: maximize saleable delivery subject to a profit floor or a budget, then compare achievable profit.

A service target may be infeasible. Report that status rather than quietly relaxing the target. A target sweep is a useful way to explore the trade-off. If using weighted sums instead, normalize monetary and volume terms before assigning weights; do not directly add KZT and kg. Decide how to handle ties and zero-demand scenarios.

## 6. Constraints to formulate and review
The team should independently write the indexed equations for the following conditions and validate their units and summation indices.

| Constraint | Required behavior |
|---|---|
| Stock | Total dispatched kg of each product from an origin cannot exceed available stock. |
| Demand | Total saleable kg of each product received by a destination cannot exceed demand. Unmet demand is allowed unless a service target requires otherwise. |
| Trip activation and capacity | A vehicle can carry cargo only on a selected trip; total dispatched kg on that trip cannot exceed capacity. |
| Vehicle assignment | Each vehicle can select at most one destination; it departs from its assigned origin. |
| Product freshness | Exclude product-trip pairs exceeding hard delivery duration. |
| Compatibility | Exclude products requiring refrigeration from incompatible vehicles. |
| Vehicle limits | Exclude trips exceeding round-trip distance or duration limits, or with missing outbound/return routes. |
| Budget (optional) | Total relevant trip expenditure cannot exceed the scenario budget; define whether procurement is included. |
| Service (optional) | Aggregate saleable delivery must reach the specified share of demand; consider fairness per destination as an extension. |
| Domains | Shipment quantities nonnegative; trip selections binary. |

With fixed routes, precomputed saleable fractions and binary trip selection, the candidate problem is a mixed-integer linear program (MILP). Verify linearity explicitly: avoid products of two decision variables. A pure LP relaxation may provide an upper bound for a profit-maximization MILP, but fractional vehicle trips are not operationally valid.

## 7. Algorithm comparisons
Routing: Dijkstra vs A* using exactly the same directed graph, endpoints, weights and path validity checks. Record path distance, runtime and expanded nodes if the implementations expose that count consistently. Do not expect A* to always outperform Dijkstra.

Allocation: a greedy heuristic vs MILP under the same feasible trip options, stock, demand, fleet, service constraints and accounting. A greedy candidate could prioritize profitable feasible allocations while tracking remaining resources and incremental trip activation costs. The team must define its ranking, tie breaking, service handling and stopping rules explicitly. Do not compare an infeasible greedy result as if it satisfied the same requirements. A greedy failure to meet a service target is a meaningful experimental outcome, not a reason to change its result silently.

## 8. Evaluation metrics
| Metric | Interpretation |
|---|---|
| Net profit (KZT) | Main economic outcome |
| Revenue and costs (KZT) | Accounting breakdown |
| Dispatched and saleable kg | Distinguishes shipment from successful delivery |
| Spoilage kg and rate | Spoiled kg / dispatched kg; define zero-dispatch case |
| Demand fulfillment | Saleable kg / requested kg; define zero-demand case |
| Round-trip km and fuel liters | Resource use |
| Runtime (seconds) | Measure graph loading, routing and optimization separately |
| Feasibility / solver status | Include violations, incumbent and bound where available |
| Optimality gap | Solver-reported gap; separate from baseline comparison |

If reporting percentage profit improvement, use a positive, nonzero baseline or report absolute differences instead. Do not label the MILP incumbent optimal without solver evidence. Use the same machine and time limits for repeatable comparisons.

## 9. Proposed experiments
| Scenario | Suggested configuration | Research question |
|---|---|---|
| Small | 2 origins, 4 destinations, 3 products, 4 vehicles | Can the team validate feasibility and accounting by hand? |
| Medium | 3 origins, 15 destinations, 5 products, 15 vehicles | Does optimization improve profit or service over greedy? |
| Large | 5 origins, 50 destinations, 8 products, 40 vehicles | How do runtime and solution quality scale? |
| Fuel sensitivity | 0.8×, 1.0×, 1.5×, 2.0× assumed fuel price | How does the chosen allocation change? |
| Freshness sensitivity | Vary recommended/hard durations and loss slopes | How sensitive are product mix and losses? |
| Scarcity | Reduce available stock or vehicle capacity | How are scarce resources allocated? |
| Service trade-off | Sweep feasible minimum service targets | What profit/service compromises arise? |
| Routing comparison | Repeated origin/destination pairs at varied distances | Are path costs consistent and runtimes different? |

Sizes and multipliers are proposed, not measured. Use several random seeds per generated scenario, record configurations, and report dispersion as well as averages. Avoid assuming every service target is feasible. Include zero stock, no demand, unreachable destinations, insufficient capacity, unprofitable trips and hard deadline boundary cases.

## 10. Validation and limitations
Create tiny instances with manually checkable allocations, verify all constraints independently, reconcile accounting and confirm known shortest paths on a synthetic directed graph. Compare greedy and MILP via a common evaluator. Record solver status, time limits, seeds, environment and input versions.

Limitations: deterministic demand; estimated rather than live travel time; simplified spoilage; one destination and at most one trip per vehicle; no detailed cold-chain physics, loading sequence, service-level fairness or vehicle scheduling. An extension to multi-stop VRP would require visit sequencing and arrival-time-dependent freshness, not merely another shortest-path call.

## 11. Decisions for team review
Choose a primary objective policy, service target interpretation, cost accounting treatment, product time assumptions, graph weights and baseline design. Independently derive the full objective and indexed constraints, test them on small instances, and confirm the scope with the instructor before coding. Use these design notes for permitted conceptual discussion, not as a substitute for assessed work.
