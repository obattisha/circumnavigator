"""Dated flight import and indexed UTC departures."""
import csv
from bisect import bisect_left, bisect_right
from datetime import datetime, timedelta, timezone

from .airlabs_client import FlightFrequency

UTC = timezone.utc
DAY = timedelta(days=1)


def load_csv(path, airports):
    """Read individual nonstop flights, without inferring weekly repetitions."""
    pairs = {}
    with open(path, newline='', encoding='utf-8-sig') as file:
        rows = csv.DictReader(file)
        required = {'origin', 'destination', 'flight', 'departure_utc', 'arrival_utc'}
        if not required.issubset(rows.fieldnames or ()):
            raise ValueError(f"Expected columns {sorted(required)}")
        for row in rows:
            try:
                src, dst, number = (row[k].strip().upper() for k in ('origin', 'destination', 'flight'))
                if src not in airports or dst not in airports or src == dst or not number:
                    raise ValueError("unknown airport, identical endpoints or missing flight")
                dep, arr = (datetime.fromisoformat(row[k].replace('Z', '+00:00'))
                            for k in ('departure_utc', 'arrival_utc'))
                if any(t.utcoffset() != timedelta(0) or t.second or t.microsecond for t in (dep, arr)):
                    raise ValueError("expected minute precision and explicit UTC offsets")
                if not timedelta(0) < arr - dep < DAY:
                    raise ValueError("nonstop duration must be positive and under 24h")
                flight = FlightFrequency(number, number[:2], src, dst, dep.time(), arr.time(),
                                         (arr-dep) // timedelta(minutes=1),
                                         frozenset([dep.weekday()]), arr.date() > dep.date(), dep.date())
                pairs.setdefault((src, dst), []).append(flight)
            except (AttributeError, ValueError) as exc:
                raise ValueError(f"{path} row {rows.line_num}: {exc}") from exc
    if not pairs:
        raise ValueError("Empty schedule")
    return pairs


class Timetable:
    def __init__(self, flights, calendar):
        unique = {}
        for flight in flights:
            days = (flight.departure_date,) if flight.departure_date else calendar
            for day in days:
                if day not in calendar or not flight.operates_on(day.weekday()):
                    continue
                dep = datetime.combine(day, flight.dep_utc, UTC)
                arr = datetime.combine(day + DAY * flight.overnight, flight.arr_utc, UTC)
                if arr > dep:
                    unique.setdefault((dep, arr), flight.flight_iata)
        self.events = sorted((dep, arr, number) for (dep, arr), number in unique.items())
        self.times = [event[0] for event in self.events]

    def between(self, earliest, latest):
        return self.events[bisect_left(self.times, earliest):bisect_right(self.times, latest)]
