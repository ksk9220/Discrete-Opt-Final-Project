# Flight routing under global and regional policies for aviation sector emissions: 
## A case study of intercontinental flights with EU layovers
This repository contains all files and code related to final project for IE-GY 9113 (Applied Research in Discrete Optimization) Fall 2026

## Problem Summary:
Commercial aviation represents 2% of annual global CO2 emissions, of which 60% comes
from international flights. International flights have limited and generally expensive
technological options for reducing their CO2 emission footprint including switching to
sustainable aviation fuels i.e. SAF and investment in more fuel-efficient aircraft.
Policy efforts have therefore focused on:
1) Offset emissions from international flights by purchasing equivalent carbon
credits from other sectors (CORSIA, starting 2027)
2) Pay a per-ton carbon tax on flight emissions (EU ETS proposal, from 2026)
3) Make binding purchases of SAF (EU: 6% SAF by 2030, 20% SAF by 2035).

Intercontinental flights typically operate with a hub and spoke model using connecting
flights in Europe (LHR, CDG, AMS) and Gulf region (IST, DXB, DOH) to serve passengers
more efficiently. However, stringent climate policies in EU will increase cost of flying from
EU hubs and encourage passengers to avoid these flights using these hubs for their
carbon leakage. For example, long-haul flights between North America and Asia can
reroute their layovers from EU hubs into gulf hubs to avoid compliance costs. (Note that
some flights will still need to make stops at EU airports to fulfill demand originating in/out
of EU). This may end up increasing overall fuel emissions, contrary to stated policy goals.
This phenomenon is called carbon leakage.

In this project, we will take a scenario-based approach to analyze these problems in the
context of CORSIA and EU climate policies. We will also quantify the compliance costs
and extent of carbon leakage due to EU aviation policies.

## Relevance to stakeholders: 
The results of this study would appeal to a broad set of
stakeholders including airlines (rerouting and scheduling of flights/ compliance burden of
CORSIA and ETS), passengers (flight tickets, travel time and travel plans), and
policymakers (what are the most effective policy levers for aviation decarbonization).

## Mathematical formulation:
Given a fixed set of trip demand between origin and destination (O-D) pairs of airports
and a pool of different flights in the inventory to serve that demand, an airline operator
must decide (a) flight itineraries: which flights to serve which routes at what times, (b)
passenger assignment to each itinerary, (c) fuel choice: share of conventional fossil
with carbon offsets to cover the emissions and SAF for each flight itinerary.

We will formulate this as an operating cost (fuel + policy compliance)
minimization problem for airline operator with the following family of constraints:
1) Passenger demand fulfilment between each O-D pair
2) Flight capacity and aircraft inventory constraints
3) Aircraft balance across the airports (including connecting flights, minimum
connection time)
4) Fuel consumption across flights (load-dependent, function of passengers on
board, flights can carry extra fuel than needed for trip i.e. tankering)
5) Fuel supply constraints by airport
6) Scenario-specific policy constraints: Emission offsets above a threshold under
CORSIA, SAF share in fuels purchased at EU airports, ETS carbon price for
emissions on outbound flights (under 5000 km) from EU airports, EU antitankering
rule (flights must purchase fuel at EU airports)

## Research questions:
1) What are the optimal flight routing and passenger assignment decisions under
each scenario?
2) What is the optimal mix of fuel choices on international flights under each
scenario?
3) How much of the traffic and emissions shift to non-EU hubs (for example IST, DXB,
DOH instead of AMS, FRA, CDG) in each scenario compared to the baseline?
4) Which scenario has the lowest cost of abatement per ton of CO2 (defined as total
operating cost divided by fuel CO2 emissions avoided from baseline)?
