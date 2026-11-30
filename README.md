# Carbon Control Tower

A standalone web application, styled after the Celonis platform, for decarbonizing corporate business travel toward Net Zero 2030. It rebuilds an MSBA capstone's Celonis Studio dashboards as a single self-contained page, including a process explorer and a variant explorer built from the trip event log.

**Live app:** https://alec-prime.github.io/carbon-control-tower/

**Run it locally:** open `index.html` in a browser. The page needs no server and no build step: data, charts and map are inlined. Only the Inter font loads from Google Fonts.

## The story

One app, two packages. **Data Exploration** shows the data as booked, where the only policy applied is the lead-time rule coded in Celonis. Its **Policy Simulator** is the only way into the **Carbon Control Tower**: set the policies, the 2030 target and the adherence improvement, then press Enter. A black-and-green splash plays the scenario, runs the clock a year forward and opens the Tower; click it to skip straight in. The Tower is a simulated 2025 with those settings live; the scenario banner at the bottom of each page links back to the simulator, and the logo returns to Data Exploration. Filters (region, business unit, purpose, booking month) apply across every view.

| Package | Dashboard | What it shows |
|---|---|---|
| Data Exploration | Emissions Overview | Emissions overview, region with the destination map, business unit and purpose, transport mode. |
| | Policy & Adherence Explorer | **Policy Recommendations:** where each of the four policy areas stands as booked (seat class split, internal-trip blocks, rail-corridor dot plot, long-haul slope chart, by business unit). **Process Adherence:** the lead-time rule, the only policy in force (share of trips breaking it, breaches approved anyway, by business unit) and how often the booking process is broken. |
| | Policy Simulator | The four policies to enact, the target (default 40%), the adherence improvement (default 96%, learned along an S-shaped curve from January to November 2025) and the Enter button. It only applies settings; results are reported in the Tower. |
| | Data Trust | Totals reconcile across tables; long haul recounts from coordinates. |
| Carbon Control Tower | Executive Summary | This month and year to date against budget and process compliance; a second tab, **Policy impact**, has the four policy KPIs (2024 as booked vs 2025), all four together, the waterfall and monthly emissions. |
| | Compliance | For the current month (any month selectable) at company, business unit or employee grain: adherence to each of the four policies, a Variant Explorer for that scope, and compliance by month. |
| | Alert Inbox | Every process alert, newest first, at company, business unit or employee grain, with alert volume by month; open an alert to approve, ask for a rebook or decline. |
| | How This Is Simulated | The method below, with the scenario and its results. |

### How the Control Tower data is simulated

No new data enters the app. The policies go live on 1 Jan 2025 and the Tower's today is 30 Nov 2025. Every trip booked Jan–Nov 2024 is booked again one year later by the same employee, unit and route. For each enacted rule a trip would break, it follows the rule with probability equal to the adherence improvement times the share learned by that month (an S-shaped learning curve: 2% in Jan, 40% in May, 88% in Aug, 100% in Nov); each trip's draw is fixed by its trip ID, so raising adherence only adds compliers. Following a rule: video avoids the whole trip; economy subtracts the cabin saving; rail subtracts the rail saving; a long-haul trip booked after its unit used the month's budget (counted in booking order) is deferred; booking earlier changes no carbon. A trip that still breaks a rule raises an alert to the manager. Managers acted on every alert booked before 16 Oct 2025; alerts booked from 16 Oct to 30 Nov are new and open. The yearly goal is 2024 as booked less the target, accruing a twelfth a month; the Executive Summary tracks the running total and the year-end projection against it. Approver decisions are kept in memory for the session only.

## Repository layout

```
index.html                 Built app (open this)
src/app.html               App template: UI, charts, policy engine
src/process-explorer.js    Process explorer component
src/world-map.json         Pre-projected country paths for the map
data/derived/data.json     Filterable data cube (region × BU × purpose × long-haul × booking month) plus the facts Data Trust quotes
data/derived/pe.json       Process graph, variants, each trip's booking-stage variant (TV) and event-level CO2e from the event log
data/derived/ops.json      One row per trip: employee, the five booking rules it breaks, avoidable tCO2e
data/raw/                  Source CSVs (not committed; see below)
pipeline/                  Python and Node scripts that rebuild everything above
```

## Rebuilding from source data

The app reads the data pool tables directly. Nothing is modelled or calibrated.

1. Put the five tables in `data/raw/`:
   - `CASES.csv`: one row per trip (87,053), with carbon, cost, lead time and process attributes
   - `LEGS.csv`: one row per transport leg (99,925), with `Leg_CO2e` and the per-leg alternatives `Alt_Economy_Leg_CO2e` and `Alt_Rail_Leg_CO2e`
   - `ACTIVITIES.csv`: the event log (895,366 events), with `Event_CO2e` and `CO2eAllocation`
   - `DIM_CITY.csv`: city coordinates and countries
   - `DIM_MODE.csv`: mode family, cabin tier, fuel type and premium flag
2. Run:

```bash
pip install -r requirements.txt
python pipeline/load_data.py      # loads and reconciles the five tables
python pipeline/aggregate.py      # writes data/derived/data.json
python pipeline/operate.py        # writes data/derived/ops.json
python pipeline/process_log.py    # writes data/derived/pe.json
python pipeline/assemble.py       # inlines everything into index.html
```

`pipeline/world_map.js` regenerates `src/world-map.json`. You only need it to change the map projection: `cd pipeline && npm install && node world_map.js`.

## Where the carbon figures come from

Every tCO2e figure is a value in the source tables. The totals are 232,981 t: 226,485 t transport (`LEGS.Leg_CO2e`, departure plus return) and 6,496 t hotels (`CASES.Hotel_CO2e`).

- **Policy savings** use the pipeline's own alternatives on each leg. Cabin saving is `Leg_CO2e − Alt_Economy_Leg_CO2e` (76,976 t, equal to `CASES.CabinCapSaving_CO2e`); rail saving is the remaining seat's carbon minus `Alt_Rail_Leg_CO2e` on corridor flights. Policies apply in order (economy, then rail, then video, then the long-haul budget), so the four add up exactly to the total cut: 76,976 + 1,262 + 17,410 + 12,152 = 107,800 t (46.3%).
- **Booking rules** (Enforce) per trip: lead time (`CASES.OutOfPolicy`), a premium flight, an internal meeting flown, a corridor flight, and a long-haul trip booked after its unit's monthly budget was used (budget = Jan–Jun 2024 monthly average minus 10%, in booking order from `ACTIVITIES`). 42,973 trips break at least one: 3,875 High (3+ rules), 13,509 Medium, 25,589 Low.
- **Cabin dollars** are premium leg cost × (1 − 1 / 2.5), directional: $72,533,278. The 2.5 is the Celonis `premium_fare_multiple`, set in `pipeline/common.py`.
- **Event carbon** is `ACTIVITIES.Event_CO2e`. Departure and return carbon sit on the travel events, hotel carbon on Book Lodging, and carbon with no matching travel event is "Held at booking" (37,264 t, 16.0%, on 33,428 trips).
- **Long haul** is a flight over 3,700 km by `distance_km`: 60,390 legs on 51,873 trips. A great-circle recount from `DIM_CITY` gives the same counts.
- **Lead time** is measured on the booking clock, from the first Book Mode of Transportation to the first departure, taken from `ACTIVITIES`. `CASES.LeadTimeDays` uses the confirmation clock instead, which is why its breach median is 0.02 days.

`load_data.py` checks the tables against each other before anything is built: legs, hotels, events and trips tie out to the kilogram, every leg's mode matches `DIM_MODE`, and every city has coordinates and a matching country in `DIM_CITY`. The Data Trust view shows the same checks.

## Known data findings

- **Corridor flight legs:** 7,078 on 10 corridors, where a corridor is a route with a train booking and a flight distance under 1,200 km. Rail carries 24.3% of corridor legs (2,268 train legs).
- **Berlin–Madrid:** 336 train legs at about 1,851 km flight distance, so it falls outside the 1,200 km corridor threshold. Data Trust flags it.
- **Sydney–Perth by train:** 3 legs flagged `IsAnomalousRoute`; they sit outside the corridor list.
- **Booking lead time:** measured from first booking to first departure, no trip booked 14 or more days ahead breaks the rule. 44.8% of breaches are booked under 3 days ahead, 20.7% at 3–6 days and 30.9% at 7–13 days.
- **Approval:** 96.4% of breaching trips are still approved.
