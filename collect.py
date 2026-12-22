"""Collect dated public schedules and audit record-route coverage."""
import argparse
import csv
import json
import re
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx

from config import ANTIPODAL_ROUTE_PAIRS, SIX_CONTINENT_PAIRS, SUPPLEMENTAL_PAIRS
from circumnavigator.data.loader import load_airports

# Include historical controls even if the current geometry filters reject them.
CONTROLS = [
    "HKG YVR FRA HKG", "SYD SCL PTY MAD ALG DXB SYD", "PVG AKL EZE AMS PVG",
    "LAX DOH BNE LAX", "DOH AKL LAX MAD DOH", "LHR HKG AKL CHC AKL LAX LHR",
]
ZONES = {"DOH": "Asia/Qatar", "IST": "Europe/Istanbul", "DSS": "Africa/Dakar"}
UTC = timezone.utc


def edges(route):
    codes = route.split()
    return list(zip(codes, codes[1:]))


def local_leg(day, departure, arrival, minutes, zones):
    """Reject nonexistent/ambiguous local times and inconsistent block times."""
    local = datetime.combine(day, datetime.strptime(departure, "%H:%M").time())
    start, finish = zones
    if not 0 < minutes < 1440:
        raise ValueError("invalid duration")
    if local.replace(tzinfo=start, fold=0).utcoffset() != local.replace(tzinfo=start, fold=1).utcoffset():
        raise ValueError("DST transition")
    dep = local.replace(tzinfo=start).astimezone(UTC)
    arr = dep + timedelta(minutes=minutes)
    if arr.astimezone(finish).strftime("%H:%M") != arrival:
        raise ValueError("arrival mismatch")
    return dep, arr


def dated_rows(page, zones, start, end):
    rows = set()
    rejected = 0
    for raw in re.findall(r"openDay\(event, (\{.*?\})\)'", page):
        try:
            item = json.loads(raw)
            dep, arr = local_leg(date.fromisoformat(item["date"]), item["time"][:5],
                                 item["arrival_time"][:5], int(item["elapsed_time"]), zones)
            if not item["flight"]:
                raise ValueError("missing number")
            rows.add((item["flight"], dep, arr))
        except (KeyError, TypeError, ValueError):
            rejected += 1
    return rows, rejected


def weekdays(spec):
    if spec == "Daily":
        return set(range(7))
    names = "Mon Tue Wed Thu Fri Sat Sun".split()
    days = set()
    for group in spec.split(","):
        parts = group.split("-")
        first, last = names.index(parts[0]), names.index(parts[-1])
        days.update(range(first, last + 1))
    return days


def projected_rows(page, zones, start, end):
    """FlightMapper recurring local times. Never blend these with dated rows."""
    rows = set()
    rejected = 0
    for block in re.findall(r'<tr class="(?:odd|even)">(.*?)</tr>', page, re.S):
        if "Non-stop" not in block or "Codeshare flight" in block:
            continue
        try:
            spec = re.search(r"<td[^>]*>\s*([A-Za-z,-]+)\s", block)
            number = re.search(r'<a href="/flight/[^"]+">([A-Z0-9]{2}) (\d+[A-Z]?)</a>', block)
            validity = re.search(r'Effective (?:from )?([\d-]{10})(?: through ([\d-]{10}))?', block)
            if not validity:
                # Do not extrapolate a schedule with no known effective start.
                continue
            if not number or not spec:
                raise ValueError("unrecognized service")
            days = weekdays(spec[1])
            dep, arr, duration = re.findall(r'\b\d{1,2}:\d{2}\b', block)
            hours, minutes = map(int, duration.split(":"))
            day = max(start - timedelta(days=1), date.fromisoformat(validity[1]))
            last = min(end, date.fromisoformat(validity[2])) if validity[2] else end
            while day <= last:
                if day.weekday() in days:
                    try:
                        times = local_leg(day, dep, arr, hours*60 + minutes, zones)
                        rows.add((number[1]+number[2], *times))
                    except ValueError:
                        rejected += 1
                day += timedelta(days=1)
        except ValueError:
            rejected += 1
    return rows, rejected


def collect(args):
    airports = load_airports()
    controls = {pair for route in CONTROLS for pair in edges(route)}
    pairs = controls.copy()
    if not args.controls_only:
        pairs.update(SUPPLEMENTAL_PAIRS + ANTIPODAL_ROUTE_PAIRS + SIX_CONTINENT_PAIRS)
    lists = [] if args.controls_only else [Path(__file__).with_name("additional_pairs.txt")]
    if args.pairs:
        lists.append(args.pairs)
    for file in lists:
        for line in file.read_text().splitlines():
            if not re.fullmatch("[A-Z]{3}-[A-Z]{3}", line):
                raise ValueError(f"Expected AAA-BBB, got {line!r}")
            pairs.add(tuple(line.split("-")))
    end = args.start + timedelta(days=args.days)
    projected = args.source == "flightmapper"
    folder = args.output / args.source
    folder.mkdir(parents=True, exist_ok=True)
    cache = args.cache or folder / "pages"
    cache.mkdir(parents=True, exist_ok=True)
    flights = []
    audit = []
    present = set()
    with httpx.Client(timeout=45) as client:
        for src, dst in sorted(pairs, key=lambda p: (p not in controls, p)):
            key = f"{src}_{dst}" if projected else f"{src}-{dst}"
            base = "https://info.flightmapper.net/route/YY_" if projected else "https://www.flightsfrom.com/"
            url = base + key
            path = cache / key
            rejected = 0
            selected = []
            try:
                zones = [ZoneInfo(ZONES.get(k, airports[k].tz)) for k in (src, dst)]
                if not args.offline and (not path.exists() or time.time()-path.stat().st_mtime > 86400):
                    time.sleep(0.5)
                    response = client.get(url)
                    if response.status_code in (403, 429):
                        raise RuntimeError(f"Provider refused access ({response.status_code}), stopping")
                    response.raise_for_status()
                    path.write_text(response.text, encoding="utf-8")
                page = path.read_text(encoding="utf-8")
                parse = projected_rows if projected else dated_rows
                rows, rejected = parse(page, zones, args.start, end)
                selected = sorted((n, d, a) for n, d, a in rows if args.start <= d.date() < end)
                status = "ok" if selected else "outside window" if rows else "no usable rows"
                if "set as inactive" in page and not selected:
                    status = "listed inactive"
            except FileNotFoundError:
                status = "missing cached page"
            except (httpx.HTTPError, OSError, KeyError, ValueError) as exc:
                status = f"{type(exc).__name__}: {exc}"
            if selected:
                present.add((src, dst))
            dates = sorted({d.date() for _, d, _ in selected})
            audit.append([src, dst, (src, dst) in controls, status, len(selected), len(dates),
                          " ".join(map(str, dates)), rejected, url])
            flights.extend((src, dst, n, d.isoformat(), a.isoformat()) for n, d, a in selected)
    for name, header, data in [
        ("coverage", "origin destination control status rows distinct_days utc_dates rejected url", audit),
        ("schedules", "origin destination flight departure_utc arrival_utc", flights),
    ]:
        with (folder / f"{name}.csv").open("w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(header.split())
            writer.writerows(data)
    print(f"{args.source}: {len(flights)} departures on {len(present)}/{len(pairs)} pairs")
    for route in CONTROLS:
        missing = ["-".join(pair) for pair in edges(route) if pair not in present]
        print(route, "missing " + ", ".join(missing) if missing else "all pairs represented")
    if not flights:
        raise SystemExit("No usable schedules. Inspect coverage.csv")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=["flightsfrom", "flightmapper"], default="flightsfrom",
                        help="FlightsFrom dated snapshots or FlightMapper projections")
    parser.add_argument("--start", type=date.fromisoformat, required=True)
    parser.add_argument("--days", type=int, default=15, help="UTC departure days including onward flights")
    parser.add_argument("--output", type=Path, default=Path("output"))
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--offline", action="store_true", help="Only read saved route pages")
    parser.add_argument("--controls-only", action="store_true")
    parser.add_argument("--pairs", type=Path, help="Additional airport pairs, AAA-BBB per line")
    options = parser.parse_args()
    if options.days < 1:
        parser.error("--days must be positive")
    collect(options)
