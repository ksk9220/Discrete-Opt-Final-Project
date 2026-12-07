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
