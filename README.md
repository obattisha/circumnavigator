# Circumnavigator

Find the fastest scheduled trip for each distinct airport sequence. Compare against the public Guinness listings for [scheduled flights](https://www.guinnessworldrecords.com/world-records/63169-fastest-circumnavigation-on-scheduled-flights) (44h 33m 39s), [approximate antipodes](https://www.guinnessworldrecords.com/world-records/63167-fastest-circumnavigation-by-scheduled-flights-through-approx-antipodal-points) (52h 34m), or six continents [solo](https://www.guinnessworldrecords.com/world-records/fastest-circumnavigation-by-scheduled-flights-visiting-six-continents-) (58h 11m) and [team](https://www.guinnessworldrecords.com/world-records/504805-fastest-circumnavigation-by-scheduled-flights-visiting-six-continents-team) (56h 56m).

### Collect and audit public schedules

Run from the repository root after installing the requirements. Start with a small audit of past itineraries. Omit `--controls-only` to include all configured pairs and the extra links in `additional_pairs.txt` (578 pairs total). Add another file of AAA-BBB lines with `--pairs FILE`.

```bash
python collect.py --start 2026-12-27 --days 15 --controls-only
python collect.py --start 2026-12-27 --days 15
python main.py --schedule-csv output/flightsfrom/schedules.csv --start-date 2026-12-27 --search-days 11 --direction both --max-legs 5
python collect.py --start 2026-12-27 --days 90 --controls-only --source flightmapper
```

Choose dates that match the source. FlightsFrom supplies the dates visible on each public route page, often just one week. The date filter cannot retrieve other weeks. FlightMapper outputs **projections** from recurring weekdays and effective dates. Open-ended services may be stale. The parser excludes codeshares labeled as such and schedules without an effective start. Keep the sources separate and check operating dates with the airline.

Each source directory contains `schedules.csv` and `coverage.csv`. Check the latter for actual UTC departure dates per pair, missing links, failed pages, rejected rows and source URLs. Local clocks and block time must agree after conversion. A missing row gives no proof of cancellation. All pairs being present does not guarantee feasible connections. Allow several extra days of onward departures after the last start date. Pages are cached for 24 hours. Use `--offline` to reprocess saved pages without fetching them. Stop on provider refusal and respect provider terms. These public snapshots serve as diagnostics. For systematic coverage use a licensed dated schedule export.

### Search a dated timetable

Install requirements, then provide a CSV of scheduled nonstops with explicit UTC timestamps, minute precision and block times under 24 hours. Each row operates once. Include onward flights beyond the final start date. OpenFlights airport metadata downloads on first use. This mode skips the route prefilter and AirLabs.

```csv
origin,destination,flight,departure_utc,arrival_utc
SFO,DOH,QR738,2026-12-28T23:50Z,2026-12-29T15:10Z
DOH,SYD,VA4,2026-12-29T17:15Z,2026-12-30T07:20Z
SYD,SFO,QF73,2026-12-30T10:25Z,2026-12-30T23:55Z
```

```bash
python main.py --schedule-csv flights.csv --start-date 2026-12-28 --direction both
python main.py --schedule-csv flights.csv --start-date 2026-12-28 --antipodal --direction both --buffer-minutes 30
python main.py --schedule-csv flights.csv --start-date 2026-12-28 --six-continents
python -m unittest
```

The three example rows give a 48h 05m loop in the first command. The other modes need a larger file. Each dated run overwrites `output/results.json`. Add `--team` to compare a six-continent trip with the team time.

### What the optimizer guarantees

Within the input timetable, it searches simple cycles returning to the same airport with no intermediate airport repeated. Every UTC departure on a requested start date is eligible. Elapsed time runs from first scheduled departure to last scheduled arrival. At each stop the allowed wait runs from the country minimum plus `--buffer-minutes` to the country minimum plus `--max-wait-hours` converted to minutes.

For each airport sequence the solver keeps the latest start for each distinct arrival instant. All onward options are identical at that instant. It indexes departures by time and computes optimistic flight time and distance bounds back to the origin for each remaining leg count. These bounds can discard a branch without losing a faster solution. Worst-case runtime still grows exponentially with leg count.

- Standard loops require at least three legs, consistent longitude direction, 360° coverage and a modeled 36,787.559 km floor. Use `--skip-min-distance` for exploratory searches.
- Antipodal loops also require airports in both hemispheres and a pair within the latitude and longitude tolerances independently (5° each).
- Six-continent loops use the country mapping in config.py, with no direction or distance restriction. Same-continent connections are allowed.

Results depend on timetable coverage and the selected limits. Without a CSV the program uses a subset of route pairs and cached weekly AirLabs frequencies, which may be stale. The JSON field `beats_record` compares scheduled time only. Obtain current written rules before booking, including distance, antipodes, plane changes, timing and evidence. Verify operating dates, ticket availability, transit rights and actual airline connection minima separately.

## Historical results from April 2026

These figures predate the search rewrite and use the team benchmark for six continents. Treat the timing and delay discussion as historical hypotheses.

### Circumnavigation (FAI/Guinness)

**Records landscape:**

| Record | Time | Route | Distance | Notes |
|--------|------|-------|----------|-------|
| FAI (Concorde, unbeatable subsonic) | 44h 06m | LAX → LHR → BAH → SIN → BKK → MNL → NRT → HNL → LAX | 37,082 km | David Springbett, Jan 1980 |
| Guinness GWR 63169 (current) | 44h 33m 39s | HKG → YVR → FRA → HKG | ~27,500 km | Nov 21–23, 2024 — likely below 36,787 km FAI floor |
| **Subsonic record to beat** | **46h 23m 11s** | **LAX → DOH → BNE → LAX** | **37,215 km** | Umit Sabanci, Aug 2022 — FAI-compliant |

**Best found: LAX → DOH → BNE → LAX — 47h 20m** (scheduled, April 2026)

The optimizer independently converged on the same route as Sabanci's record: LAX → DOH → BNE → LAX. The 57-minute gap from the 46h 23m record is recoverable through real-world flight timing (see below).

**Top 10 routes (eastbound, April 2026 schedules, all ≥36,787 km FAI-compliant):**

| # | Route | Elapsed | Distance |
|---|-------|---------|----------|
| 1 | LAX → DOH → BNE → LAX | 47h 20m | 37,210 km |
| 2 | YVR → FRA → SIN → SYD → YVR | 49h 45m | 37,136 km |
| 3 | DOH → BNE → LAX → MUC → DOH | 50h 35m | 37,782 km |
| 4 | LHR → DXB → SYD → YVR → LHR | 50h 40m | 37,621 km |
| 5 | LHR → DOH → BNE → LAX → LHR | 50h 50m | 37,865 km |
| 6 | SFO → DXB → SYD → HNL → SFO | 50h 55m | 37,091 km |
| 7 | LAX → DXB → SYD → HNL → LAX | 50h 56m | 37,723 km |
| 8 | BNE → LAX → CDG → DXB → BNE | 51h 00m | 37,854 km |
| 9 | BNE → LAX → MUC → DXB → BNE | 51h 00m | 37,692 km |
| 10 | BNE → LAX → LHR → DXB → BNE | 51h 00m | 37,770 km |

`output/results.json` contains all 60 valid FAI-compliant routes found.

**Leg details for LAX → DOH → BNE → LAX (April 2026 schedules):**

| Flight | Leg | Dep (UTC) | Arr (UTC) | Block |
|--------|-----|-----------|-----------|-------|
| AA8226 (QR codeshare) | LAX → DOH | Apr 7 23:10 | Apr 8 14:50 | 940 min |
| AT5735 (QR codeshare) | DOH → BNE | Apr 8 17:20 | Apr 9 07:30 | 850 min |
| AA7380 (QF codeshare) | BNE → LAX | Apr 9 09:40 | Apr 9 22:30 | 770 min |

#### Why the scheduled 47h 20m can beat the 46h 23m record in practice

Guinness elapsed time is measured from **actual first departure to actual last arrival**. Intermediate early arrivals are irrelevant — you wait for the next scheduled connection. The only variables that affect total elapsed time are:

1. **First departure delay** — a late QR LAX→DOH departure *reduces* elapsed time (clock starts later, last arrival unchanged)
2. **Last arrival** — an early QF BNE→LAX arrival *reduces* elapsed time
3. **Connection integrity** — delays must not cause a missed connection at DOH or BNE

Sabanci's own 46h 23m 11s relied on exactly this: QR LAX→DOH routinely departs 20–60 minutes late at LAX due to slot congestion and pushback queues, and QF BNE→LAX carries generous block padding that frequently delivers early arrivals at LAX.

A 57-minute late departure from LAX (within normal variance) + 15-minute early BNE→LAX arrival = **~45h 58m actual**, beating Sabanci's record.

### Six continents
Best found: **SYD → SCL → PTY → MAD → ALG → DXB → SYD — 58h 10m** (Wednesday Apr 8 departure)

| # | Route | Elapsed | vs Record |
|---|-------|---------|-----------|
| 1 | SYD → SCL → PTY → MAD → ALG → DXB → SYD | 58h 10m | +1h 14m |
| 2 | MEL → SCL → PTY → MAD → ALG → DOH → MEL | 59h 20m | +2h 24m |
| 3 | MEL → SCL → PTY → MAD → ALG → DXB → MEL | 59h 25m | +2h 29m |
| 4 | DXB → SYD → SCL → PTY → MAD → ALG → DXB | 62h 55m | +5h 59m |

Route 1 is the exact record-holder pattern (MU4082/QF27 / CM498 / BA4222 / IB1377 / EK758 / EK414) reproduced with April 2026 schedules. The route is only feasible on **Wednesday/Saturday/Monday departures** from SYD — BA4222 (PTY→MAD) operates Mon/Wed/Sat only, and the SYD→SCL→PTY chain arrives PTY the same day it departs SYD.

#### Why the record is 1h 14m faster than today's best schedule

The 56h 56m record uses the same six flights. The gap is almost entirely explained by one change: **QF27 now departs SYD at 01:20 UTC (12:20 AEDT)** versus **02:29 UTC (13:29 AEDT) in January 2018** — 1h 09m earlier. Since EK414 still arrives SYD at 11:30 UTC, the last arrival is unchanged, and starting the clock 1h 09m earlier adds ~1h 09m to elapsed time. The remaining ~5 min comes from EK758 (ALG→DXB) now departing 35 min later (14:45 vs 14:10 UTC in 2018), though this does not affect the EK414 connection since there is still a 50-minute window at DXB.

### Antipodal circumnavigation

**Current record:** Andrew Fisher, 52h 34m 00s — PVG → AKL → EZE → AMS → PVG (January 21–23, 2018)
Antipodal pair: PVG (31.1°N 121.8°E) ↔ EZE (34.8°S 58.5°W) — lat_off 3.68°, lon_off 0.34°

**Best found: DOH → AKL → LAX → MAD → DOH — 52h 55m** (scheduled, April 2026)
Antipodal pair: AKL (37.0°S 174.8°E) ↔ MAD (40.5°N 3.7°W) — lat_off 3.46°, lon_off 1.65°

The search found 68 near-antipodal airport pairs across the long-haul graph. The AKL↔MAD pair dominates the top results because it sits on two of the most efficient transoceanic corridors (Australasia–North America and US West Coast–Europe).

**Top 10 routes (both directions, April 2026 schedules):**

| # | Route | Elapsed | vs 52h34m | Antipodal pair |
|---|-------|---------|-----------|----------------|
| 1 | DOH → AKL → LAX → MAD → DOH | 52h 55m | +21m | AKL ↔ MAD |
| 2 | PEK → AKL → SCL → MAD → PEK | 54h 15m | +1h 41m | AKL ↔ MAD |
| 3 | MAD → DOH → AKL → LAX → MAD | 54h 15m | +1h 41m | MAD ↔ AKL |
| 4 | MAD → PEK → AKL → SCL → MAD | 55h 10m | +2h 36m | AKL ↔ MAD |
| 5 | MAD → ICN → ATL → EZE → MAD | 55h 45m | +3h 11m | ICN ↔ EZE |
| 6 | MAD → ICN → JFK → EZE → MAD | 55h 45m | +3h 11m | ICN ↔ EZE |
| 7 | EZE → CDG → ICN → ATL → EZE | 56h 40m | +4h 06m | EZE ↔ ICN |
| 8 | AKL → EZE → MAD → DXB → PER → AKL | 57h 15m | +4h 41m | AKL ↔ MAD |
| 10 | MAD → PEK → AKL → EZE → MAD | 58h 00m | +5h 26m | AKL ↔ MAD |
| 11 | AKL → EZE → FRA → PVG → AKL | 58h 10m | +5h 36m | EZE ↔ PVG |

Route #3 is the same loop as #1 starting from MAD instead of DOH — the 1h20m gap is exactly the cost of including the DOH layover inside the elapsed clock. Route #11 uses Fisher's original EZE↔PVG antipodal pair but is 5h36m slower than the best route.

---

#### Why the scheduled 52h55m can beat the 52h34m record in practice

The Guinness elapsed time is measured from **actual first departure to actual last arrival**. Intermediate early arrivals are irrelevant — you wait for the next scheduled connection anyway. The only variables that affect total elapsed time are:

1. **First departure delay** — a late QR920 departure from DOH *reduces* elapsed time (clock starts later, last arrival is unchanged)
2. **Last arrival** — an early IB6226 arrival at DOH *reduces* elapsed time
3. **Connection integrity** — delays must not cause a missed connection

Fisher's own 52h34m relied on exactly this: NZ284 departed PVG **28 minutes late** (clock started later) and MU772 arrived PVG **8 minutes early** — 36 minutes of savings off his 53h10m timetable.

For the DOH→AKL→LAX→MAD→DOH route, the key constraint is that **QR920 must depart DOH on a Saturday, Tuesday, or Thursday (UTC)** — otherwise IB352 (LAX→MAD, which operates Sun/Wed/Fri) does not run when NZ6 arrives at LAX.

#### Historical analysis: Winter 2025/26 (Oct 2025 – Mar 2026)

Using actual flight data from flightera.net, 12 dates in the Winter 2025/26 schedule period would have beaten Fisher's record, assuming all connections were made:

| QR920 dep date | Day | QR920 dep delay | IB6226 arr delay | **Actual elapsed** | vs 52h34m |
|----------------|-----|-----------------|------------------|-------------------|-----------|
| Dec 25, 2025 | Thu | +38 min late | −8 min early | **51h 31m** | **−1h 03m** |
| Jan 17, 2026 | Sat | +27 min late | −3 min early | **51h 58m** | −36 min |
| Feb 19, 2026 | Thu | +30 min late | +5 min late | **52h 00m** | −34 min |
| Dec 27, 2025 | Sat | +24 min late | +2 min late | **52h 09m** | −25 min |
| Jan 31, 2026 | Sat | +23 min late | on time | **52h 09m** | −25 min |
| Jan 22, 2026 | Thu | +28 min late | +14 min late | **52h 13m** | −21 min |
| Feb 12, 2026 | Thu | +27 min late | +12 min late | **52h 13m** | −21 min |
| Jan 24, 2026 | Sat | +24 min late | +10 min late | **52h 17m** | −17 min |
| Jan 29, 2026 | Thu | +24 min late | +12 min late | **52h 19m** | −15 min |
| Dec 11, 2025 | Thu | +22 min late | +13 min late | **52h 24m** | −10 min |
| Feb 17, 2026 | Tue | +22 min late | +14 min late | **52h 25m** | −9 min |
| Dec 23, 2025 | Tue | +11 min late | −1 min early | **52h 32m** | −2 min |

QR920 routinely departs DOH 20–40 minutes late due to standard slot and pushback delays, which directly shaves time off the elapsed total. No date in this dataset showed a QR920 AKL arrival delay ≥90 minutes (the threshold for missing the NZ6 connection).

**~30% of valid Sat/Tue/Thu departures in the Dec–Feb window beat the record.** November and late February/March were weaker periods due to IB6226 running chronically late out of Madrid.

**Optimal attempt window: December–January, departing DOH on Saturday or Thursday.**

---

## Setup

**Requirements:** Python 3.11+, [httpx](https://www.python-httpx.org/)

```bash
pip install httpx
```

No API key is required to run Phase 1 (geometry only). For weekly schedule searches without a CSV, set an AirLabs API key:

```bash
export AIRLABS_API_KEY=your_key_here
```

Check [AirLabs plan coverage](https://airlabs.co/docs/routes) for UTC times, durations and operating weekdays. Pagination can consume several calls per airport pair. The v2 cache ignores legacy first-page files, refreshes positive responses after 24 hours and empty ones after one hour. Failed pages are never saved.

---

## Usage

```bash
# Circumnavigation — eastbound, top 20 results
python3 main.py --direction eastbound --max-legs 4 --top 20

# Circumnavigation — both directions, 30 results
python3 main.py --direction both --max-legs 4 --top 30

# Phase 1 geometry preview (no API key needed)
python3 main.py --geometry-only --direction eastbound --top 30

# Restrict to a specific origin airport
python3 main.py --start HKG --direction eastbound

# Six-continent world trip search
python3 main.py --six-continents --start-date 2026-04-07 --search-days 7 --top 20

# Six-continent from a specific origin
python3 main.py --six-continents --start SYD --start-date 2026-04-11 --search-days 1

# Antipodal circumnavigation (Andrew Fisher's record)
python3 main.py --antipodal --direction both --top 20

# Antipodal — wider date window, both directions
python3 main.py --antipodal --direction both --start-date 2026-12-01 --search-days 14 --top 20
```

### Key options

| Flag | Default | Description |
|------|---------|-------------|
| `--direction` | `eastbound` | `eastbound`, `westbound`, or `both` |
| `--max-legs` | `4` | Max flight legs per route |
| `--start-date` | today | First UTC departure date to try |
| `--search-days` | `7` | Number of consecutive dates to search |
| `--budget-hours` | `89` | Prune routes exceeding this time (2× record) |
| `--max-wait-hours` | `24` | Max connection wait before giving up |
| `--six-continents` | off | Enable six-continent mode |
| `--max-legs-6c` | `7` | Max legs for six-continent search |
| `--geometry-only` | off | Phase 1 only, no API calls |

---

## Project structure

```
circumnavigator/
├── main.py                          # CLI entry point
├── config.py                        # Constants, route pairs, continent mapping
├── circumnavigator/
│   ├── data/
│   │   ├── airports.py              # Airport dataclass
│   │   ├── loader.py                # OpenFlights data loader
│   │   └── routes.py                # Graph builder
│   ├── geometry/
│   │   ├── distance.py              # Haversine formula
│   │   └── longitude.py             # Longitude delta / direction helpers
│   ├── phase1/
│   │   └── enumerator.py            # DFS route geometry search
│   ├── phase2/
│   │   ├── timetable.py             # Dated import and time index
│   │   ├── airlabs_client.py        # AirLabs API + disk cache
│   │   └── static_scheduler.py      # ScheduledRoute / ScheduledLeg dataclasses
│   ├── geometry/
│   │   ├── antipodal.py             # Near-antipodal pair detection + build_antipodal_partners()
│   ├── search/
│   │   ├── engine.py                # Shared bounded search
│   │   ├── time_space.py            # Standard search interface
│   │   ├── six_continents.py        # Six-continent search interface
│   │   └── antipodal.py             # Antipodal search interface
│   └── phase3/
│       └── reporter.py              # Formatted output + JSON persistence
└── data/                            # Auto-downloaded OpenFlights files (gitignored)
```

---

## Data sources

- **[OpenFlights](https://openflights.org/data)** — airport coordinates, nonstop route graph (public domain)
- **[AirLabs Routes API](https://airlabs.co)** — scheduled departure/arrival times, days of operation (free tier, API key required)

---

## Records being targeted

| Record | Time | Route | Date | Notes |
|--------|------|-------|------|-------|
| Circumnavigation (FAI, Concorde) | 44h 06m | LAX → LHR → BAH → SIN → BKK → MNL → NRT → HNL → LAX | Jan 1980 | Springbett; unbeatable by subsonic |
| Circumnavigation (Guinness GWR 63169) | 44h 33m 39s | HKG → YVR → FRA → HKG | Nov 21–23, 2024 | ~27,500 km — likely below FAI distance floor |
| **Circumnavigation (subsonic, FAI-compliant)** | **46h 23m 11s** | **LAX → DOH → BNE → LAX** | **Aug 2022** | **Sabanci; 37,215 km — actual target** |
| Six continents fastest | 56h 56m 00s | SYD → SCL → PTY → MAD → ALG → DXB → SYD | — | |
| Antipodal circumnavigation | 52h 34m 00s | PVG → AKL → EZE → AMS → PVG | Jan 21–23, 2018 | Andrew Fisher |
