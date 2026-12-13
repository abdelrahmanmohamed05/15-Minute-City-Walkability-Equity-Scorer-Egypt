# How the Simulator estimates impact

The Simulator answers one question: *if a service existed at this spot, who could
reach it on foot?* It is an estimate, not a routed walk. The endpoint is
`POST /api/v1/areas/{area_id}/simulate` and it accepts up to five places at a
time.

## What it does

1. Reads the served accessibility table for the area: for every walkable home
   location (about every 250 m), the number of services reachable within 5, 10
   and 15 minutes, the nearest time and distance per service category, and the
   residents living there. Only locations marked as connected to the pedestrian
   network are used, the same filter the Equity numbers use.
2. Measures the straight-line distance from each home to each new place and
   converts it into walking minutes:

   `new time (min) = straight-line metres × detour factor ÷ 80`

   The walking speed is 4.8 km/h (80 metres per minute) from
   `geospatial/config/accessibility.yaml`.
3. Keeps the new place only when it is within 15 minutes **and** closer than the
   home's current nearest service of that kind. When it is kept, the 5, 10 and
   15-minute reachable counts for that category, and the all-category totals,
   increase by one for every time band the new place satisfies.
4. Recomputes the same access measures the app already shows, with the same
   definitions and thresholds:
   - **at least one service within 5 / 10 / 15 minutes** — the recorded
     `reachable_total_*` count is above zero;
   - **no service within 15 minutes** — `reachable_total_15m` is zero;
   - **limited access** — the accessibility score (the same weighting and service
     targets as the walkability pipeline) is below 30.0, from
     `geospatial/config/equity.yaml`.
5. Reports residents before and after by summing the allocated population of the
   affected home locations and divides by the valid allocated population of the
   area. It also returns up to 500 improved locations as a map layer.

Walkability scores are **not** recalculated. Only access to services changes.

## The detour factor

A straight line is shorter than a walk along streets. For each area and service
category the simulator compares the recorded network distance to the nearest
existing service with the straight-line distance to that same service, for every
home that has one, and takes the median ratio. The factor is clamped to
[1.1, 2.0].

- A category needs at least 10 usable comparisons; otherwise the area-wide median
  across the other categories is used.
- If the area has no usable comparisons at all, 1.35 is used.
- The factor and its sample count are returned in the response `metadata` only;
  they are never shown in the interface.

## Calibration error

The table below is produced by
`backend/scripts/calibrate_simulator.py`. For each area and category it predicts
the nearest-service time for every home (straight-line × calibrated detour ÷ 80)
and compares it with the recorded nearest time from the served accessibility
table.

| Area | Category | Detour | Samples | Median error | Within ±2 min | Origins | Note |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| obour_city | healthcare | 1.297 | 33 | 0.74 min | 87.9% | 217 | |
| obour_city | education | 1.366 | 78 | 1.01 min | 76.9% | 217 | |
| obour_city | grocery | 1.356 | 140 | 1.07 min | 72.9% | 217 | |
| obour_city | parks_recreation | 1.344 | 52 | 1.24 min | 69.2% | 217 | |
| obour_city | public_transport | 1.350 | 0 | — | — | 217 | area fallback (no mapped stops) |
| heliopolis | healthcare | 1.363 | 129 | 0.56 min | 88.4% | 140 | |
| heliopolis | education | 1.393 | 118 | 0.86 min | 87.3% | 140 | |
| heliopolis | grocery | 1.361 | 116 | 0.64 min | 87.9% | 140 | |
| heliopolis | parks_recreation | 1.484 | 126 | 1.00 min | 73.8% | 140 | |
| heliopolis | public_transport | 1.348 | 104 | 0.71 min | 83.7% | 140 | |
| nasr_city | healthcare | 1.498 | 450 | 1.31 min | 68.0% | 1045 | |
| nasr_city | education | 1.482 | 430 | 1.16 min | 71.9% | 1045 | |
| nasr_city | grocery | 1.441 | 590 | 0.87 min | 74.7% | 1045 | |
| nasr_city | parks_recreation | 1.533 | 737 | 1.08 min | 71.0% | 1045 | |
| nasr_city | public_transport | 1.355 | 374 | 1.22 min | 70.6% | 1045 | |

Reading the table: the median error is between **0.56 and 1.31 minutes**, and
between **68% and 88%** of home locations are predicted within ±2 minutes of the
recorded value. No area or category is above the 3-minute threshold that would
add a calibration warning to the API `method` note. The exception is Obour City
public transport: there are no mapped stops, so there is nothing to calibrate
and the area-wide fallback (1.35) is used. The API method note always says so for
categories with too few recorded walking times.

The comparison is fitted and evaluated on the same served data, so it is
optimistic: it shows that the detour is a reasonable average, not that an
individual home will be off by less than two minutes.

## Assumptions

- People walk on average at 4.8 km/h.
- The extra length of a real walk over a straight line is roughly constant within
  a city and service category.
- A new place behaves like an existing mapped place of the same category.
- Residents are counted where the population allocation put them; the same
  modelled 2020 WorldPop estimates are used as on the Equity page.

## Limits

- It is **not** a route on the street network: no crossings, barriers, slopes,
  one-way footpaths or closed paths are taken into account.
- Only access to services changes; the walkability score, street connectivity,
  service variety and street density are untouched.
- The mapped services are incomplete (Obour City public transport has no mapped
  stops at all). A category with no mapped services is reported as
  `hypothetical_categories`, and its result shows what *could* change if services
  existed, not what is reachable today.
- Population is modelled, not a census count, and homes whose nearest service is
  beyond the 15-minute cut-off have no recorded nearest time; for those the saved
  time is measured against the 15-minute mark.
- Up to 500 improved locations are returned on the map; the resident totals use
  every location.
