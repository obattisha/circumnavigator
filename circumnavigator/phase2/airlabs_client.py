"""AirLabs weekly route frequencies with paginated, expiring disk cache."""

from __future__ import annotations

import json
import os
import sys
import tempfile
from time import time as now
from dataclasses import dataclass
from datetime import date, datetime, time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from typing import Optional

import httpx

from config import AIRLABS_API_KEY, AIRLABS_ROUTES_URL, API_CACHE_DIR

# AirLabs day-name → Python weekday (Mon=0 … Sun=6)
_DAY_MAP = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}


@dataclass(frozen=True)
class FlightFrequency:
    """One scheduled nonstop service between two airports."""
    flight_iata: str          # e.g. "AC837"
    airline_iata: str         # e.g. "AC"
    dep_iata: str
    arr_iata: str
    dep_utc: time             # scheduled UTC departure (HH:MM)
    arr_utc: time             # scheduled UTC arrival  (HH:MM)
    duration_min: int         # block time in minutes
    days: frozenset[int]      # Python weekdays this flight operates (Mon=0)
    overnight: bool           # arrival is next calendar day after departure
    departure_date: date | None = None  # None for recurring weekly service

    def operates_on(self, weekday: int) -> bool:
        return weekday in self.days


def _cache_path(dep: str, arr: str) -> str:
    return os.path.join(API_CACHE_DIR, f"airlabs_v2_{dep}_{arr}.json")


def _load_cache(dep: str, arr: str) -> Optional[list[dict]]:
    p = _cache_path(dep, arr)
    try:
        age = now() - os.path.getmtime(p)
        with open(p, encoding="utf-8") as f:
            rows = json.load(f)
        if isinstance(rows, list) and age < (86400 if rows else 3600):
            return rows
    except (FileNotFoundError, json.JSONDecodeError):
        pass
    return None


def _save_cache(dep: str, arr: str, data: list[dict]) -> None:
    os.makedirs(API_CACHE_DIR, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=API_CACHE_DIR, delete=False) as f:
        json.dump(data, f)
    os.replace(f.name, _cache_path(dep, arr))


def fetch_routes(dep: str, arr: str) -> list[dict]:
    """Cache only complete responses. Never include the API key in errors."""
    cached = _load_cache(dep, arr)
    if cached is not None:
        return cached
    if not AIRLABS_API_KEY:
        raise RuntimeError("Set AIRLABS_API_KEY or use --schedule-csv.")
    rows = []
    seen = set()
    while True:
        try:
            response = httpx.get(
                AIRLABS_ROUTES_URL, timeout=30,
                params={"dep_iata": dep, "arr_iata": arr, "api_key": AIRLABS_API_KEY,
                        "offset": len(rows)},
            )
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise RuntimeError(f"AirLabs request failed ({type(exc).__name__})") from None
        page = payload.get("response") if isinstance(payload, dict) else None
        if not isinstance(page, list) or payload.get("error"):
            raise RuntimeError("AirLabs rejected the request or returned invalid data")
        more = payload.get("request", {}).get("has_more", False)
        signature = json.dumps(page, sort_keys=True)
        if signature in seen or (more and not page):
            raise RuntimeError("AirLabs pagination stalled")
        seen.add(signature)
        rows.extend(page)
        if not more:
            break
    if rows and not parse_frequencies(rows):
        raise RuntimeError("No usable AirLabs times or weekdays. Check API plan and fields.")
    _save_cache(dep, arr, rows)
    return rows


def _parse_time(s: str) -> time:
    """Parse 'HH:MM' string to datetime.time."""
    h, m = s.split(":")
    return time(int(h), int(m))


def _utc_day_shift(row, dep_utc, airports):
    """AirLabs days refer to local departures. Resolve midnight and date-line shifts."""
    if not row.get("dep_time"):
        return 0
    local = _parse_time(row["dep_time"])
    delta = (local.hour - dep_utc.hour) * 60 + local.minute - dep_utc.minute
    # Local minus UTC clock difference = UTC offset + 24h * UTC date shift.
    # A reference offset disambiguates UTC+13 from UTC-11 even across DST.
    airport = (airports or {}).get(row["dep_iata"])
    zone = getattr(airport, "tz", None)
    if zone:
        try:
            offset = datetime(date.today().year, 1, 1, tzinfo=ZoneInfo(zone)).utcoffset()
            return round((delta - offset.total_seconds() / 60) / 1440)
        except (ZoneInfoNotFoundError, ValueError):
            pass
    return round(delta / 1440)


def parse_frequencies(raw: list[dict], airports=None) -> list[FlightFrequency]:
    """Convert raw AirLabs route records into FlightFrequency objects."""
    result: list[FlightFrequency] = []
    for r in raw:
        try:
            dep_utc = _parse_time(r["dep_time_utc"])
            arr_utc = _parse_time(r["arr_time_utc"])
            duration = int(r.get("duration") or 0)
            if duration <= 0:
                continue   # skip placeholder/bad records with no block time
            raw_days = r.get("days") or []
            shift = _utc_day_shift(r, dep_utc, airports)
            days = frozenset((_DAY_MAP[d] + shift) % 7 for d in raw_days if d in _DAY_MAP)
            if not days:
                continue  # Unknown operating days cannot support a connection.
            # Overnight: arrival clock-time is earlier than departure
            overnight = arr_utc < dep_utc
            result.append(FlightFrequency(
                flight_iata=r.get("flight_iata") or "",
                airline_iata=r.get("airline_iata", ""),
                dep_iata=r["dep_iata"],
                arr_iata=r["arr_iata"],
                dep_utc=dep_utc,
                arr_utc=arr_utc,
                duration_min=duration,
                days=days,
                overnight=overnight,
            ))
        except (KeyError, ValueError, AttributeError, TypeError):
            continue
    # Sort by departure time for deterministic processing
    result.sort(key=lambda f: f.dep_utc)
    return result


def prefetch_all_pairs(
    pairs: list[tuple[str, str]],
    verbose: bool = True,
    airports=None,
) -> dict[tuple[str, str], list[FlightFrequency]]:
    """Fetch (and cache) routes for every (dep, arr) pair.

    Returns dict mapping (dep, arr) → list of FlightFrequency.
    Unexpired pairs on disk are loaded without hitting the network.
    """
    pairs = list(dict.fromkeys(pairs))
    result: dict[tuple[str, str], list[FlightFrequency]] = {}
    need_fetch = []
    for pair in pairs:
        raw = _load_cache(*pair)
        if raw is None:
            need_fetch.append(pair)
        else:
            result[pair] = parse_frequencies(raw, airports)
    if need_fetch and not AIRLABS_API_KEY:
        raise RuntimeError("Uncached pairs require AIRLABS_API_KEY or --schedule-csv")
    cached_count = len(pairs) - len(need_fetch)

    if verbose:
        print(
            f"Route pairs: {len(pairs)} total, "
            f"{cached_count} cached, {len(need_fetch)} to fetch",
            file=sys.stderr,
        )

    failures = consecutive = 0
    for i, (dep, arr) in enumerate(need_fetch, 1):
        if verbose:
            print(f"  [{i}/{len(need_fetch)}] Fetching {dep}→{arr} ...", file=sys.stderr)
        try:
            raw = fetch_routes(dep, arr)
            result[(dep, arr)] = parse_frequencies(raw, airports)
            consecutive = 0
        except RuntimeError as e:
            failures += 1
            consecutive += 1
            if consecutive >= 3:
                raise RuntimeError("Three consecutive AirLabs requests failed. Check credentials and quota.") from e
            print(f"  WARNING: {dep}→{arr} failed: {e}", file=sys.stderr)
            result[(dep, arr)] = []

    if verbose:
        print(f"AirLabs: {sum(bool(v) for v in result.values())}/{len(pairs)} pairs "
              f"with usable frequencies, {failures} requests failed.", file=sys.stderr)
    if failures and not any(result.values()):
        raise RuntimeError("AirLabs returned no usable schedules and requests failed.")
    return result
