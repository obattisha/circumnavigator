from datetime import date, time
from itertools import product
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import unittest

from circumnavigator.data.airports import Airport
from circumnavigator.phase2.airlabs_client import FlightFrequency
from circumnavigator.phase2.timetable import load_csv
from circumnavigator.search import time_space, six_continents, antipodal


MONDAY = date(2026, 12, 28)


def airport(code, lon, lat=0, country="XX"):
    return Airport(code, code, code, "", country, lat, lon, "UTC")


def flight(pair, dep, arr, day=0):
    return FlightFrequency(f"{pair}{dep}", "", *pair, time(dep), time(arr),
                           ((arr-dep) % 24)*60, frozenset([day]), arr < dep)


class SearchTests(unittest.TestCase):
    def setUp(self):
        self.airports = {"A": airport("A", 0), "B": airport("B", 120), "C": airport("C", -120)}
        self.flights = {tuple(pair): [flight(pair, dep, arr)]
                        for pair, dep, arr in [('AB', 1, 2), ('BC', 3, 4), ('CA', 5, 6)]}

    def solve(self, solver=time_space.search, **options):
        return solver(["A"], self.flights, self.airports, [MONDAY], verbose=False, **options)

    def test_buffer_and_distance(self):
        self.assertFalse(self.solve(buffer_minutes=1))
        self.airports = {k: airport(k, v.lon, 50) for k, v in self.airports.items()}
        self.assertFalse(self.solve())
        self.assertTrue(self.solve(require_min_distance=False))
        self.assertFalse(self.solve(require_min_distance=False, direction="westbound"))

    def test_evening_and_overnight(self):
        self.flights["A", "B"].append(flight("AB", 22, 1))
        self.flights["B", "C"] = [flight("BC", 2, 4, 1)]
        self.flights["C", "A"] = [flight("CA", 5, 6, 1)]
        result, = self.solve(max_wait_hours=0)
        self.assertEqual(result.total_elapsed_seconds, 8*3600)
        self.assertEqual(result.legs[1].connection_minutes, 60)

    def test_later_departure_arrives_first(self):
        self.flights["B", "C"] = [flight("BC", 3, 9), flight("BC", 4, 5)]
        self.flights["C", "A"] = [flight("CA", 6, 7)]
        self.assertEqual(self.solve()[0].total_elapsed_seconds, 6*3600)

    def test_later_arrival_required_by_wait_limit(self):
        self.flights["B", "C"].append(flight("BC", 4, 6))
        self.flights["C", "A"] = [flight("CA", 8, 9)]
        self.assertEqual(self.solve(max_wait_hours=1)[0].legs[1].flight_number, "BC4")

    def test_exhaustive_comparison(self):
        rng = Random(108)
        for _ in range(100):
            choices = []
            for pair in self.flights:
                slots = [(h, h+rng.randrange(1, 5)) for h in rng.sample(range(19), 6)]
                choices.append(slots)
                self.flights[pair] = [flight(pair, d, a) for d, a in slots]
            feasible = [c-d for (d, a), (e, b), (f, c) in product(*choices)
                        if 1 <= e-a <= 5 and 1 <= f-b <= 5 and c-d <= 15]
            got = self.solve(max_wait_hours=4, budget_hours=15)
            self.assertEqual([r.total_elapsed_seconds for r in got],
                             [min(feasible)*3600] if feasible else [])

    def test_antipodal_requires_both_hemispheres_and_pair(self):
        pairs = {"B": frozenset("C"), "C": frozenset("B")}
        self.assertFalse(self.solve(antipodal.search, antipodal_partners=pairs))
        self.airports.update(B=airport("B", 120, -1), C=airport("C", -120, 1))
        self.assertFalse(self.solve(antipodal.search, antipodal_partners={}))
        self.assertEqual(self.solve(antipodal.search, antipodal_partners=pairs)[0].record_seconds,
                         52*3600+34*60)

    def test_same_continent_return_and_team(self):
        self.airports = {k: airport(k, 0, country=cc) for k, cc in
                         zip("ABCDEFG", ["ES", "DZ", "QA", "AU", "CL", "PA", "FR"])}
        self.flights = {tuple(p): [flight(p, i*3, i*3+1)] for i, p in
                        enumerate(["AB", "BC", "CD", "DE", "EF", "FG", "GA"])}
        self.assertFalse(self.solve(six_continents.search, max_legs=6))
        self.assertEqual(self.solve(six_continents.search)[0].record_seconds, 58*3600+11*60)
        self.assertEqual(self.solve(six_continents.search, team=True)[0].record_seconds,
                         56*3600+56*60)

    def test_dated_flights_do_not_repeat(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "flights.csv"
            header = "origin,destination,flight,departure_utc,arrival_utc\n"
            path.write_text(header+"A,B,AB1,2027-01-04T01:00Z,2027-01-04T02:00Z\n")
            self.flights.update(load_csv(path, self.airports))
            self.assertFalse(self.solve())
            path.write_text(header+"A,B,AB1,2026-12-28T01:00,2026-12-28T02:00\n")
            with self.assertRaises(ValueError):
                load_csv(path, self.airports)
