from datetime import date, datetime, timezone
import json
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch
from zoneinfo import ZoneInfo

from collect import dated_rows, projected_rows
from circumnavigator.phase2 import airlabs_client as api


class CollectionTests(TestCase):
    def test_local_date_and_overnight(self):
        raw = dict(flight="AB12", date="2027-01-01", time="01:00:00",
                   arrival_time="03:00:00", elapsed_time=180)
        page = "openDay(event, " + json.dumps(raw) + ")'"
        zones = ZoneInfo("Asia/Tokyo"), ZoneInfo("Asia/Hong_Kong")
        rows, errors = dated_rows(page*2, zones, None, None)
        self.assertEqual(errors, 0)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows.pop()[1], datetime(2026, 12, 31, 16, tzinfo=timezone.utc))
        self.assertEqual(dated_rows(page, zones[::-1], None, None), (set(), 1))

    def test_weekdays_and_validity(self):
        page = """<tr class="odd"><td>Mon-Wed,Fri
        12:00 14:00 <a href="/flight/test">AB 123</a>
        Non-stop Example 2:00
        Effective 2027-01-05 through 2027-01-08</td></tr>"""
        rows, errors = projected_rows(page, (timezone.utc, timezone.utc),
                                      date(2027, 1, 1), date(2027, 1, 15))
        self.assertEqual(errors, 0)
        self.assertEqual(sorted(d.day for _, d, _ in rows), [5, 6, 8])
        marketing = page.replace("</td>", "Codeshare flight, operated by AB</td>")
        self.assertFalse(projected_rows(marketing, (timezone.utc, timezone.utc),
                                        date(2027, 1, 1), date(2027, 1, 15))[0])


class AirLabsTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        config = patch.multiple(api, API_CACHE_DIR=temp.name, AIRLABS_API_KEY="test")
        config.start()
        self.addCleanup(config.stop)
        self.row = dict(dep_iata="AAA", arr_iata="BBB", dep_time_utc="01:00",
                        arr_time_utc="02:00", days=["mon"], duration=60)

    def test_local_departure_weekdays_become_utc(self):
        for local, utc, zone, expected in [
            ("18:15", "02:15", "America/Los_Angeles", 1),
            ("00:25", "16:25", "Asia/Shanghai", 6),
            ("20:55", "07:55", "Pacific/Auckland", 0),
            ("01:00", "12:00", "Pacific/Auckland", 6),
        ]:
            with self.subTest(zone=zone, local=local):
                raw = dict(self.row, dep_time=local, dep_time_utc=utc)
                flight, = api.parse_frequencies([raw], {"AAA": Mock(tz=zone)})
                self.assertEqual(flight.days, {expected})

    def response(self, payload):
        response = Mock()
        response.json.return_value = payload
        return response

    @patch.object(api.httpx, "get")
    def test_pagination_and_cache(self, get):
        get.side_effect = [
            self.response({"request": {"has_more": True}, "response": [self.row]}),
            self.response({"request": {"has_more": False}, "response": [dict(self.row, flight_iata="BB1")]}),
        ]
        for _ in range(2):
            self.assertEqual(len(api.fetch_routes("AAA", "BBB")), 2)
        self.assertEqual([c.kwargs["params"]["offset"] for c in get.call_args_list], [0, 1])

    @patch.object(api.httpx, "get")
    def test_partial_or_repeated_pages_never_cached(self, get):
        first = self.response({"request": {"has_more": True}, "response": [self.row]})
        for last in (first, self.response({"error": {"message": "quota"}})):
            get.side_effect = [first, last]
            with self.assertRaises(RuntimeError):
                api.fetch_routes("AAA", "BBB")
            self.assertIsNone(api._load_cache("AAA", "BBB"))

    @patch.object(api.httpx, "get")
    def test_empty_expiry_and_unknown_days(self, get):
        self.assertEqual(api.parse_frequencies([dict(self.row, days=[])]), [])
        get.return_value = self.response({"response": []})
        self.assertEqual(api.fetch_routes("AAA", "BBB"), [])
        with patch.object(api, "now", return_value=api.now()+3601):
            self.assertIsNone(api._load_cache("AAA", "BBB"))
