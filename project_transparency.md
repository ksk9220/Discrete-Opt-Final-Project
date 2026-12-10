# Final Project: Transparency Log

Record of Claude's input on the student's drafts. Original `.txt` files are preserved unedited; the student owns all formulation and modeling decisions.

---

## Step 1: Basic flight scheduling and passenger assignment (`project_1a.txt`)

### Round 1 (2026-12-07): review with hints only, no corrections or edits
Hints given on:
1. Passenger flows need to carry origin/destination information so that connections are possible; passengers also need a way to wait at an airport; demand needs a service window.
2. Aircraft conservation over time is missing (battery state-of-charge analogy); initial and terminal conditions.
3. Flight duration in time slots is undefined.
4. Seat capacity parameter and flight-passenger linking constraint are missing; weak vs. strong form; unmet demand.
5. Objective is incomplete: empty weight and passenger weight; linearity.
6. Refueling expression does not give the purchase quantity; fuel state variable can be deferred to the tankering step.
7. Symmetry from indexing identical aircraft; shorter development horizon.
8. Conditions under which hub-and-spoke can emerge (fixed per-flight fuel and consolidation).

Information provided by Claude:
- Great-circle distances (haversine): JFK-BOM 12,532 km; via LHR 12,752 km; via CDG 12,827 km; via DOH 13,060 km.
- LHR is not in the EU, so EU ETS / ReFuelEU would not apply to it as an EU hub.
- A "no tankering" baseline would leave the anti-tankering scenario with nothing to change.
- Roadmap of later modeling steps.

Formulation changes adopted by the student: see Round 2.

### Round 2 (2026-12-07): review of `project_1b.txt`, hints only, no edits

Student's changes: AMS replaces LHR; 2-hour slots; seat capacity `P` and linking constraint `x <= yP` (correct); parameters for speed, connection times and weights; first drafts of aircraft balance and flight duration.

Further hints given on:
1. Demand constraint direction (`<=` allows the all-zero solution).
2. Passenger commodity index, or a precomputed-itinerary alternative that handles `c_min`/`c_max` (student's choice).
3. Aircraft balance as an equality with a parked-aircraft state; flight duration as a precomputed parameter inside the balance.
4. `D` (demand) used where `d` (distance) was meant in the duration expression.
5. Deadweight must be multiplied by `y`; tank limit `F` unused; refueling block can be dropped for Step 1; horizon length.

**Student's decision:** itinerary-based passenger formulation (one of two options Claude proposed). Claude then gave hints on defining the itinerary set, the assignment variable, and its demand and capacity constraints.

### Round 3 (2026-12-07): review of `project_1c.txt`, hints only, no edits

Student's changes: 3-day horizon; path matrix, distance and duration matrices; parked-aircraft variable and balance equality; demand sign fixed; linear leg fuel expression with deadweight on `y`; refueling expression sign fixed.

Further hints given on:
1. Paths listed are single legs only; itineraries need one-stop sequences with departure slots, and their own passenger variable.
2. Demand over itineraries, capacity summed over itineraries using a leg; unserved demand and service window still open.
3. Indexing the balance with durations; aircraft index `j` is redundant with aggregated parked counts.
4. Name clashes (`P`, `D`, `f`) and mixed `p` / `k,k'` indexing.
5. Fuel state variable and refueling can be dropped for Step 1; objective is a sum of the leg fuel expression; terminal aircraft condition still open.

### Round 4 (2026-12-07): review of `project_1d.txt`, hints only, no edits

Student's changes: aggregated flight count `y`; summed objective; terminal condition (end distribution equals initial).

Student's observation: itinerary generation resembles the shift enumeration in the nurse staffing homework (HW2 Q1).

Hints given:
1. Mapping from shifts / periods / `A[t,j]` to itineraries / (leg, slot) / incidence matrix.
2. Pseudocode skeleton for enumeration, with the arrival slot and connection window left blank for the student.
3. Aircraft balance lost the arrivals term; `x` still carries `j`; demand should be indexed by origin-destination, not leg; `d_p` vs `D_p` in the objective.

### Written by Claude (at the student's request): itinerary enumeration
- `project_itineraries.py`: completed the skeleton and implemented it in Python (direct and one-stop itineraries, incidence lists).
- Conventions chosen by Claude, open to the student's revision: departures at slot start; duration rounded up to whole slots; connection departs 1 to 3 slots after the rounded arrival; all flights land within the 36-slot horizon; no return to the origin; no detour limit.

### Written by Claude (at the student's request): corrected formulation `project_1e.txt`
Direct correction of `project_1d.txt` (original unchanged). Edits:
1. Passenger variable moved from `x_j,p,t` to `x_r,i` (request, itinerary); aircraft index `j` removed everywhere.
2. Demand re-indexed by origin, destination and requested slot, with itinerary sets `I_r`, `I_f`.
3. Seat capacity summed over itineraries using each flight.
4. Aircraft balance given its arrivals term; added "departures <= parked".
5. Objective uses leg distance and passengers on each flight; added the tank-limit constraint.
6. Removed passenger-balance placeholder, fuel state variable and refueling expression.
7. Renamed clashing symbols: seats `S`, tank `Q`, margin `m`.

Modeling choices introduced by Claude, pending the student's decision: departure window `W`; unserved-demand variable with penalty `pi`; zero turnaround time; average-load tank limit.
Retained from the student's drafts: objective (fuel burn), linear leg fuel expression, seat linking, parked-aircraft balance, terminal distribution condition.

**Student's decision:** keep the unserved-demand slack `u_r` with penalty `pi` for now.

### Written by Claude (at the student's request): `project_step1.py`
- Gurobi implementation of `project_1e.txt`, figures and results in `project_results/`.
- Placeholder values chosen by Claude, not the student's data: `W = 3`, `pi = 500`, 787-9-like `S`, `w_o`, `Q`, rough `f_b = 6.5e-5`, synthetic demand (seed 1, requests at slots 0, 8, 16).
- Added a direct-only comparison run (not in the formulation) to measure the effect of connections.
- Student-specified figures added: trip summary (demand, passengers on board, seats by route) and 100% stacked direct vs. one-stop share. Claude suggested two further figures (not yet built).
- Student-requested single-aircraft timeline added. The model counts aircraft only, so the route is recovered after solving by a first-in-first-out assignment (Claude's choice).
- A failed write by Claude emptied `project_step1.py`; Claude restored it and the re-run reproduced the same fuel, flight and passenger results.
- All figures set to Arial 18 pt at the student's request.

### Formulation strength (student asked whether `project_step1.py` is strong)
- Claude's assessment: weak. LP relaxation 456.66 vs. integer optimum 610.85 (25.24% gap).
- Claude tested a tightened linking constraint in a temporary script (LP 610.03, 0.14% gap); project files unchanged. Hints given to the student, not the constraint itself.

### Written by Claude (at the student's request): `project_report.tex`
- LaTeX transcription of the model notation in `project_step1.py` and `project_itineraries.py` (sets, parameters, variables, objective, constraints). Descriptions left as placeholders for the student.

---

## Step 2: Scale-up to 7 airports and 2025 demand

**Student's decisions:** airports JFK, AMS, CDG, DXB, BOM, SIN, IST; public segment data as demand; average-day scaling of annual totals; time resolution stays at 2 hours.

Written by Claude (at the student's request):
- `project_step2_network.py` and `project_results/step2_legs.csv`: great-circle distances, leg durations, itinerary counts. Step 1 files unchanged.
- Coordinates for CDG, DXB, SIN, IST entered by Claude from memory; to be checked against OpenFlights.
- No detour limit applied; counts at several limits reported for the student's decision.
- Source check: Eurostat route tables (NL, FR, TR) end at 2024-Q4, so they hold no 2025 data. No data downloaded yet.
- Student requested a flat geographic map of Step 1 flights and itineraries, with line width as passengers flown: `project_step1_map.py`, `project_results/step1_map.png`. Claude added a `passengers_by_path` entry to the summary in `project_step1.py` (formulation unchanged).
- Student proposed dropping one airport because DXB-SIN, DXB-IST and SIN-IST had no data source. Claude corrected its own earlier report: Eurostat `avia_par_tr` has IST-DXB and IST-SIN (through 2024), so only DXB-SIN is missing. Claude recommended dropping SIN; decision pending.
- **Student's decision:** drop SIN. Network rebuilt with JFK, AMS, CDG, DXB, BOM, IST.
- With the student's approval, Claude downloaded Eurostat `avia_par_nl`, `avia_par_fr`, `avia_par_tr` (TSV) to `data/raw/eurostat/`. `project_step2_demand.py` extracts 2024 annual passengers carried (both directions) to `data/pair_passengers_eurostat.csv`: 12 of 15 pairs.
- Missing: BOM-DXB, BOM-JFK, DXB-JFK. The BTS download link redirected to the TranStats homepage and the DGCA site did not yield the files, so neither was downloaded.
- Student asked for finer demand resolution than annual. Claude added 2024 monthly extraction to `data/pair_passengers_monthly.csv`: 11 pairs with 12 months each. CDG-DXB monthly and quarterly values are flagged confidential (annual only). No within-month or time-of-day profile has been assumed.

### Step 2 solve with synthetic demand
**Student's decision:** continue with synthetic data for now, with relative demands taken from the downloaded annual data.

Written by Claude: `project_step2_solve.py` (formulation unchanged), `project_results/step2_*` figures, logs and results.

Choices made by Claude, pending the student's decision:
- Each request is one average day per direction (annual / 365 / 2, symmetric), with +/-20% noise (seed 1), at the Step 1 request slots 0, 8, 16 (16 h apart, not 24 h).
- Assumed annual passengers for pairs without data: BOM-DXB 2.39M (secondary source, unverified), BOM-JFK 0.2M and DXB-JFK 0.8M (Claude's assumptions).
- Fleet placeholder of 100 aircraft per airport, so that the fleet does not bind. Aircraft have no cost in the objective.
- Other parameters are the Step 1 placeholders; no detour limit.

Results (2024 ratios):
- With connections: fuel 12,079.5 t, 447 flights, load factor 95.9%, 0 unserved of 119,607; stopped at the 600 s limit with 0.97% gap.
- Direct only: fuel 13,296.6 t, 469 flights, load factor 87.9%; optimal in 0.5 s.

### Strengthening Step 2 (student asked for hints first)
- Claude's earlier hint (tighter per-request linking) helps little at Step 2 scale: only 6 of 90 requests are below `S`. Claude corrected this to the student.
- Claude tested in a temporary script (project files unchanged), 90 s per run: base LP 11,952.0, bound 11,962.3; per-request linking LP 11,954.3, bound 11,962.7; a rounding inequality on departures from each origin LP 11,952.9, bound 12,023.0 (gap 1.43% to 0.66%).
- Hints given; the inequality is left for the student to write.

### LaTeX formulation (`project_report.tex`)
- At the student's request, Claude updated it to Step 2: six airports, request slots `T^R`, and the synthetic demand equation. Objective and constraints unchanged; description placeholders left for the student.
- The rounding inequality is not included; the student has not written it yet.

### Itinerary matrix export
- At the student's request, Claude wrote `project_step2_export.py`: `project_results/step2_itineraries.csv` (one row per itinerary) and `step2_itinerary_matrix.csv` (flight-by-itinerary 0/1 matrix).

### Valid inequality added
- After the hints, the student asked Claude to add the inequality. Claude wrote it in `project_step1.py` (`rounding[k,t]`, used by both steps) and as a "Valid Inequality" subsection in `project_report.tex`, with description placeholders for the student.
- For requests at origin `k` in slot `t`, with total `D`, `eta = ceil(D/S)` and `rho = D - S(eta-1)`: departures from `k` in `[t, t+W]` plus (unserved of these requests)/`rho` >= `eta`.
- Step 1 optimum unchanged (610.854 t).
- Step 2 with connections, 600 s: root LP 11,952.0 to 11,952.9; best bound 11,962.9 to 12,023.5; incumbent 12,079.5 to 12,082.5; gap 0.97% to 0.49%. Previous log: `project_results/step2_with_connections_no_cut.log`.
- Step 2 direct only: same optimum 13,296.6 t; root LP 11,999.6 to 12,021.7; runtime 0.5 s to 1.7 s.
- Correction to Claude's earlier hint: overlapping request windows do not make the inequality invalid; they can only weaken it.

---

## Step 3: Representative weeks for four quarters

**Student's decisions:** one representative week per quarter; two time scales (demand per day, flights per 2-hour slot); a day's demand is cleared that day (departs that day); weekend demand 20% above a weekday; objective is the weighted sum of the representative weeks; passenger flows continuous (previously integer); unserved-demand penalty kept; total fleet cap kept; DXB-JFK set to 700,000 passengers a year. The student added the DGCA 2025 city-pair tables and four BTS 2025 reports.

Written by Claude (at the student's request):
- `project_step3_demand.py` and `data/demand_daily.csv`: directed daily demand by quarter for all 30 pairs.
- `project_step3_solve.py`: Gurobi model, figures and results (`project_results/step3_*`).
- `project_itineraries.py`: `build_itineraries` takes a horizon and a cyclic option (Steps 1 and 2 unchanged). `project_step2_solve.py`: plot functions take file names and labels.

Conventions chosen by Claude, open to the student's revision:
- The periods are calendar quarters, because the DGCA tables are quarterly (not monthly). Weights are 2025 days per quarter / 7.
- Cyclic week; slot 0 is Monday 00:00 on a single clock. Parked aircraft at slot 0 are free to place; `FLEET = 600` per quarter is a placeholder.
- Pairs with BOM use DGCA 2025 ("NEW YORK" only, Newark left out). Other pairs use Eurostat 2024 quarters by direction, averaging two reporters.
- CDG-DXB quarters are confidential: 2024 annual total with the AMS-DXB quarterly shape.
- The rounding inequality is applied per quarter, origin and day.

Data limits: years are mixed (2024 and 2025); figures are nonstop segment passengers, not true O-D; the within-week shape is assumed. The BTS reports do not list JFK-DXB (it is below their 50th pair, 734,623 passengers), so Claude's earlier 800,000 assumption was too high.

At the student's request, Claude updated `project_report.tex` to the Step 3 formulation (sets, demand derivation, variables, objective, constraints, valid inequality); description placeholders left for the student.

Results (annual, weighted; 14.33M passengers, none unserved):
- With connections: fuel 1,416,838 t, 54,802 flights, load factor 96%; stopped at the 1,200 s limit with 0.49% gap. The schedules need 87 to 137 aircraft per quarter, so `FLEET = 600` does not bind.
- Direct only: fuel 1,551,307 t, 56,065 flights, load factor 87 to 89%; 0.44% gap in 63 s.

### Daily-level formulation (`project_step3_daily.py`)
- Student asked for tightening strategies with a CORSIA/ETS focus. Claude proposed and tested in temporary scripts: flights per leg and day, weekly departure-arrival balance, and a rounding inequality over each group of airports. After the results, the student asked Claude to build it.
- Written by Claude: `project_step3_daily.py` (daily model, then slot placement) and `project_results/step3_daily_results.json`. `solve` in `project_step3_solve.py` takes optional `daily` and `mip_gap` arguments; the slot model without them is unchanged (same Gurobi fingerprint).
- With connections: fuel 1,412,176 t, bound 1,412,014 t, gap 0.0115%, 57 s, none unserved. Direct only: fuel 1,551,330 t, gap 0.0021%. The latest slot-model run reached 1,418,249 t with a 0.59% gap in 1,249 s.
- Daily formulations (LP gap / final gap / runtime): no cuts 0.767% / 0.630% / 482 s; origin-day 0.242% / 0.153% / 481 s; origin-day and groups 0.087% / 0.0086% / 50 s. The first two stopped at time limits.
- Aircraft have no cost, so "aircraft needed" differs between equally good schedules and is not an optimized fleet size.
- `project_report.tex` not updated with this formulation.
- At the student's request, Claude turned the Gurobi log on in `project_step3_daily.py`; it is shown and saved to `project_results/step3_daily_<run>.log`.
- At the student's request, Claude removed the direct-only run (`--benchmark`) from `project_step3_daily.py`. The direct-only figures above come from the earlier version.
- **Student's decision:** the two-stage formulation is the baseline, with no CORSIA or ETS compliance.
- At the student's request, Claude rewrote `project_report.tex` to that formulation only (Stage 1 daily plan, Stage 2 slot schedule, annual objective and bound); description placeholders left for the student.

---

## Case 1: CORSIA offsetting requirement (`project_case1_corsia.py`)

**Student's specification:** baseline emissions `E_tot` and fuel reported on the daily map; fossil jet at 700 $/t and 91 g CO2eq/MJ, SAF at 1200 $/t and 30 g/MJ, LHV 45 MJ/kg; SAF purchase in the tank constraint; cost objective; system-wide emission cap of 85% of `E_tot` (100% as a check); uniform SAF availability and price.

Written by Claude at the student's request: `project_case1_corsia.py`; emissions and map note in `project_step3_daily.py` (daily constraints moved into `add_daily_plan`, same Gurobi fingerprints); optional `policy` in `project_step3_solve.py`; optional `note` on the map.

Conventions chosen by Claude, open to the student's revision:
- Carbon price is a placeholder set to 0 (none was given); compliance cost is the SAF premium.
- Unserved penalty is `pi` valued at the jet fuel price (350,000 $ per passenger).
- The cap couples the quarters, so each stage is one model over all four.

Results (annual):
- Baseline: fuel 1,412,176 t, `E_tot` 5,782,862 t CO2eq, 53,240 flights.
- 100% cap: fuel 1,412,177 t, SAF 0.1 t, cost 988.5M$, 53,290 flights. 195 of 4,083 weekly flights are on a different quarter-leg-day than in the baseline (near-equal schedules).
- 85% cap: fuel 1,412,327 t, SAF 316,228 t (22.39%), cost 1,146.7M$ (+158.2M$), cap shadow price 182.1 $/t CO2eq.
- Stage 1 stopped at the 480 s limit in both runs (gaps 0.013% and 0.036%).
- `project_report.tex` not updated with this case.

---

## Case 2: EU ETS extension to departing flights (`project_case2_ets.py`)

**Student's specification:** ETS at 80 $/t CO2 on the fossil jet fuel emissions of all flights departing AMS and CDG (including AMS-CDG), added to the objective of the `project_step3_daily.py` model; compare routing, fuel cost and fuel requirement (SAF vs jet) and report the ETS paid.

Written by Claude at the student's request: `project_case2_ets.py` and its results.

Conventions chosen by Claude, open to the student's revision:
- The specification's "No cost of ETS compliance on jet fuel" is read as "on SAF", since the next line charges fossil jet fuel.
- Fuel prices, SAF properties and the unserved penalty are those of Case 1; the Case 1 emission cap is not included.
- The comparison baseline is the same model at an ETS price of 0 (fuel 1,412,164 t; `step3_daily` gave 1,412,176 t).

Results (annual, no ETS -> ETS 80 $/t):
- Fuel 1,412,164 -> 1,413,949 t, all fossil jet (no SAF in either); fuel cost 988.5 -> 989.8M$.
- ETS paid 100.2M$ (the unchanged no-ETS schedule would pay 142.5M$); total cost 1,089.9M$.
- Emissions of EU departures 1,781,592 -> 1,251,949 t CO2eq, of other departures 4,001,218 -> 4,538,171 t; total +7,310 t.
- Nonstop AMS-DXB, CDG-DXB and AMS-BOM flights drop to zero; their passengers connect through IST. 932 of 4,119 weekly flights move.
- SAF would be cheaper than jet fuel plus allowances only above 122.1 $/t CO2eq.
- Gaps 0.011% and 0.021%.
- `project_report.tex` not updated with this case.

---

## Back to one monolithic model, and a comparison of solution methods

**Student's decisions:** discard the two-stage decomposition (commit `11da1fb` holds it) and accept a higher MIP gap; compare the monolithic model without cuts, with mixed-integer rounding (MIR) cuts, and Dantzig-Wolfe column generation on the baseline, with a 600 s limit.

Written by Claude at the student's request:
- `solve` in `project_step3_solve.py`: the slot model with MIR cuts per origin-day and per airport group; the solution is saved to `project_results/step3_solution.json`.
- `project_step3_dw.py` (new) and `project_step3_ablation.py` (now the run without cuts).
- The three case scripts, `project_report_values.py` and `project_report.tex` moved to the monolithic model.
- `project_step3_daily.py` and `project_results/step3_daily_*` removed.

Conventions chosen by Claude, open to the student's revision:
- Dantzig-Wolfe: one block per quarter, origin and day; price-and-branch; the gap is measured against the LP bound.

Baseline results (fuel plus unserved penalty, in t of fuel; 600 s each):

| Method | Root LP | Best Z | Bound | Gap |
|---|---|---|---|---|
| No cuts | 1,402,153 | 1,424,733 | 1,403,578 | 1.48% |
| MIR cuts | 1,410,914 | 1,425,791 | 1,411,604 | 0.995% |
| Column generation | 1,408,793 | 1,439,496 | 1,408,793 | 2.13% |

- Column generation stopped after one pricing round without adding a column.

**Student's specification for the next policy runs:** Case 1 cap at 80% of `E_tot` (was 85%); Case 3 SAF share of 10% (was 5%). Claude changed the two constants.

**Student's specification:** SAF price of 1,900 $/t (was 1,200 $/t), for all policy cases.

**Student's decision:** the SAF mandate applies to EU departures only (AMS and CDG), as under ReFuelEU Aviation.

Written by Claude at the student's request:
- `project_case3_saf.py`: the mandate on EU departures, with routing changes reported as in Case 2.
- `project_case1_corsia.py`: evaluates the baseline schedule instead of solving, because the cap adds the same price to every tonne of fuel and no SAF is bought.
- `project_step3_solve.py`: time limit of 1,200 s for the baseline and policy cases; the method comparison stays at 600 s (`step3_mono_mir_cuts.log` holds its MIR run).
- `project_report.tex` (Case 1, Case 3 and results text) and `project_report_values.py`.

Not yet done: the policy cases have not been rerun (the Case 1 to 3 results still come from the two-stage baseline), report values are not regenerated and the PDF is not recompiled.

### Results of the policy runs (MIR cuts, 1,200 s)

| Run | Objective | Gap | Cost of compliance | Total emissions | SAF |
|---|---|---|---|---|---|
| Baseline | 1,419,810 t fuel | 0.57% | | 5.814 Mt | none |
| Case 1: CORSIA, 80% cap | 1,011.3M$ | from baseline | 17.4M$ | 5.814 Mt before offsets | none |
| Case 2: ETS 80 $/t | 1,096.8M$ | 0.72% | 102.9M$ | 5.816 Mt | none |
| Case 3: SAF 10% of EU departures | 1,033.5M$ | 0.74% | 39.6M$ | 5.733 Mt | 32,045 t |

- Emissions of EU departures fall from 1.819 Mt to 1.283 Mt (Case 2) and 1.224 Mt (Case 3), while other departures rise from 3.995 Mt to 4.533 Mt and 4.509 Mt: passengers connect through IST. The model has no cost or inconvenience for connecting and no hub capacity, so this shift is likely an upper estimate.
- The computer slept during the baseline run: it had 1,134 s of solving, and its logged runtime of 11,919 s is wall-clock time. The report shows the 1,200 s limit.
- Claude regenerated the report values and the PDF, and removed the logs left from the two-stage runs.

### Comparison figures for CDG and AMS to DXB and IST

- The student asked for the trip summary and itinerary mix plots for CDG and AMS (rows) to DXB and IST (columns), as 2 x 2 grids across the three cases.
- Claude wrote `project_case_compare.py`, which builds `compare_trip_summary.png` and `compare_itinerary_mix.png` from the saved results without solving anything.
- On the student's request, Claude added both figures with captions to the Results section of the report and recompiled the PDF.
- The student then asked for the three case maps side by side and for the direct/one-stop figure to be removed from the report. Claude added `compare_map.png` (cropped, common line-width scale, without the summary text boxes) on a landscape page and took out the figure; `compare_itinerary_mix.png` is still generated.

### Report edits after the draft review
- At the student's request, Claude added a "Statement on the Use of AI" section with a description placeholder to `project_report.tex` and moved the page break to before it.
- **Student's decision:** report only the default model against the MIR cuts; drop column generation from the report.
- Claude removed the column generation subsection from `project_report.tex` and its column from the comparison table (`project_report_values.py`), and recompiled the PDF. At the student's request, Claude then deleted `project_step3_dw.py`, its log and results, and removed it from `project_bounds_plot.py`.
