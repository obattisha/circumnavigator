"""Exact prefix search over simple airport cycles in a finite timetable."""
from datetime import timedelta
from math import ceil, inf

from config import (COUNTRY_TO_CONTINENT, GUINNESS_MIN_DISTANCE_KM,
                    MIN_CONNECTION_MINUTES, MIN_LONGITUDE_COVERAGE,
                    RECORD_TIME_SECONDS, SIX_CONTINENT_RECORD_SECONDS, SIX_CONTINENT_TEAM_SECONDS,
                    ANTIPODAL_RECORD_SECONDS)
from circumnavigator.geometry.distance import haversine
from circumnavigator.geometry.longitude import longitude_delta
from circumnavigator.phase1.enumerator import CandidateRoute
from circumnavigator.phase2.static_scheduler import ScheduledLeg, ScheduledRoute
from circumnavigator.phase2.timetable import Timetable

ALL_SIX = frozenset(("AF", "AS", "EU", "NA", "OC", "SA"))
MINUTE = timedelta(minutes=1)


def return_bounds(origin, incoming, limit):
    """Optimistic flight seconds and maximum distance home in at most k legs.

    Ignore waits, visited airports and record rules. These relaxed paths include
    every feasible completion, even when the two extrema use different paths.
    """
    bounds = [{origin: (0, 0)}]
    for _ in range(limit):
        layer = bounds[-1].copy()
        for dst, (seconds, km) in bounds[-1].items():
            for src, duration, distance in incoming.get(dst, ()):
                shortest, longest = layer.get(src, (inf, 0))
                layer[src] = min(shortest, seconds + duration), max(longest, km + distance)
        bounds.append(layer)
    return bounds


def optimize(origins, freq_map, airports, start_dates, max_legs, budget_hours,
             max_wait_hours, top_n, verbose, direction, require_distance, partners=None, team=False, buffer_minutes=0):
    if buffer_minutes < 0:
        raise ValueError("Connection buffer must be nonnegative")
    if not start_dates or top_n <= 0 or max_legs < 1 or budget_hours <= 0:
        return []
    mixed = direction == "mixed"
    target = RECORD_TIME_SECONDS
    if mixed:
        target = SIX_CONTINENT_TEAM_SECONDS if team else SIX_CONTINENT_RECORD_SECONDS
    elif partners is not None:
        target = ANTIPODAL_RECORD_SECONDS
    dates = set(start_dates)
    calendar = {day + timedelta(days=i) for day in dates
                for i in range(ceil(budget_hours / 24) + 1)}
    continents = {k: COUNTRY_TO_CONTINENT.get(v.country_code) for k, v in airports.items()}
    outbound, incoming = {}, {}
    for (src, dst), flights in freq_map.items():
        if not flights or src not in airports or dst not in airports or src == dst:
            continue
        a, b = airports[src], airports[dst]
        delta = longitude_delta(a.lon, b.lon)
        if mixed:
            if not continents[src] or not continents[dst]:
                continue
            delta = 0
        elif (delta if direction == "eastbound" else -delta) <= 0:
            continue
        table = Timetable(flights, calendar)
        if not table.events:
            continue
        km = haversine(a.lat, a.lon, b.lat, b.lon)
        duration = min((arr-dep).total_seconds() for dep, arr, _ in table.events)
        incoming.setdefault(dst, []).append((src, duration, km))
        outbound.setdefault(src, []).append((dst, km, abs(delta), table))

    best = []
    cutoff = budget_hours * 3600
    wait = timedelta(hours=max_wait_hours)

    def visit(path, distances, coverage, labels):
        nonlocal cutoff
        src = path[-1]
        connection = MINUTE * MIN_CONNECTION_MINUTES.get(
            airports[src].country_code, MIN_CONNECTION_MINUTES["default"])
        remaining = max_legs - len(path)
        for dst, km, delta, table in outbound.get(src, ()):
            closing = dst == origin
            if not closing and (not remaining or dst in path):
                continue
            seconds, max_km = bounds[remaining].get(dst, (inf, 0))
            if seconds > cutoff:
                continue
            route = path + (dst,)
            lon = coverage + delta
            if mixed:
                missing = ALL_SIX.difference(continents[k] for k in route)
                if (closing and missing) or (not closing and len(missing) + 1 > remaining):
                    continue
            else:
                if lon + (0 if closing else remaining * 180) < MIN_LONGITUDE_COVERAGE - 1e-9:
                    continue
                if require_distance and sum(distances) + km + (0 if closing else max_km) < GUINNESS_MIN_DISTANCE_KM:
                    continue
                if closing:
                    if len(path) < 3:
                        continue
                    if partners is not None:
                        if not any(set(path).intersection(partners.get(k, ())) for k in path):
                            continue
                        latitudes = [airports[k].lat for k in path]
                        if not min(latitudes) < 0 < max(latitudes):
                            continue

            # At a fixed airport prefix and arrival instant, a later first
            # departure dominates. Different arrivals must survive because a
            # maximum wait can make the earlier arrival miss a connection.
            next_labels = {}
            for arrival, legs in labels.items():
                if legs:
                    ready = arrival + connection
                    options = table.between(ready + buffer_minutes * MINUTE, ready + wait)
                else:
                    options = (e for e in table.events if e[0].date() in dates)
                for dep, arr, number in options:
                    first = legs[0].departure_utc if legs else dep
                    if (arr-first).total_seconds() + seconds > cutoff:
                        continue
                    previous = next_labels.get(arr)
                    if previous and previous[0].departure_utc >= first:
                        continue
                    leg = ScheduledLeg(src, dst, number, dep, arr, (arr-dep)//MINUTE,
                                       (dep-arrival)//MINUTE if legs else None)
                    next_labels[arr] = legs + [leg]
            if not next_labels:
                continue
            lengths = distances + [km]
            if not closing:
                visit(route, lengths, lon, next_labels)
                continue
            legs = min(next_labels.values(), key=lambda x: x[-1].arrival_utc - x[0].departure_utc)
            candidate = CandidateRoute(airports=list(route), distances_km=lengths,
                                       total_km=sum(lengths), lon_coverage=lon,
                                       direction=direction, airports_ref=airports)
            best.append(ScheduledRoute(candidate, legs, str(legs[0].departure_utc.date()),
                                       record_seconds=target))
            best.sort(key=lambda r: (r.total_elapsed_seconds, r.candidate.airports))
            del best[top_n:]
            if len(best) == top_n:
                cutoff = best[-1].total_elapsed_seconds

    for origin in sorted(set(origins).intersection(outbound, incoming)):
        bounds = return_bounds(origin, incoming, max_legs - 1)
        visit((origin,), [], 0, {None: []})
    if verbose:
        print(f"Returning {len(best)} schedules from {len(outbound)} departure airports.")
    return best
