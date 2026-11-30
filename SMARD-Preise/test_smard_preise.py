"""Fenster, Blöcke, Parsing und CSV ohne Netz."""

import csv
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from smard_preise import (
    BERLIN,
    COLUMNS,
    FILTER_PREIS,
    QUARTER_MS,
    REGION_DEFAULT,
    WEEK_MS,
    SmardError,
    chunks_for_range,
    day_end_ms,
    day_start_ms,
    format_price,
    index_url,
    interval_labels,
    parse_index,
    parse_series,
    price_rows,
    run,
    series_url,
)

MONDAY = int(datetime(2026, 1, 5, 0, 0, tzinfo=timezone.utc).timestamp() * 1000)


class UrlTest(unittest.TestCase):
    def test_index_url(self):
        self.assertEqual(
            index_url(),
            f"https://www.smard.de/app/chart_data/{FILTER_PREIS}/{REGION_DEFAULT}/index_quarterhour.json",
        )

    def test_series_url(self):
        self.assertEqual(
            series_url("DE", MONDAY),
            f"https://www.smard.de/app/chart_data/{FILTER_PREIS}/DE/{FILTER_PREIS}_DE_quarterhour_{MONDAY}.json",
        )


class ParseTest(unittest.TestCase):
    def test_parse_index_sorts(self):
        self.assertEqual(parse_index({"timestamps": [20, 10, 30]}), [10, 20, 30])
        self.assertEqual(parse_index({}), [])

    def test_parse_series_skips_null(self):
        body = {"series": [[1000, 50.5], [2000, None], [3000, -12.25]]}
        self.assertEqual(parse_series(body), [(1000, 50.5), (3000, -12.25)])


class ChunksForRangeTest(unittest.TestCase):
    def setUp(self):
        self.index = [MONDAY, MONDAY + WEEK_MS, MONDAY + 2 * WEEK_MS]

    def test_single_week_inside_one_chunk(self):
        self.assertEqual(
            chunks_for_range(self.index, MONDAY + 3 * 3600 * 1000, MONDAY + 5 * 3600 * 1000),
            [MONDAY],
        )

    def test_range_spanning_two_chunks(self):
        start = MONDAY + WEEK_MS - 3600 * 1000
        end = MONDAY + WEEK_MS + 3600 * 1000
        self.assertEqual(
            chunks_for_range(self.index, start, end),
            [MONDAY, MONDAY + WEEK_MS],
        )

    def test_last_chunk_extends_one_week(self):
        start = MONDAY + 2 * WEEK_MS + 3600 * 1000
        end = MONDAY + 2 * WEEK_MS + 2 * 3600 * 1000
        self.assertEqual(chunks_for_range(self.index, start, end), [MONDAY + 2 * WEEK_MS])

    def test_outside_all_chunks(self):
        self.assertEqual(chunks_for_range(self.index, MONDAY + 3 * WEEK_MS, MONDAY + 4 * WEEK_MS), [])
        self.assertEqual(chunks_for_range(self.index, 0, MONDAY), [])


class DayMsTest(unittest.TestCase):
    def test_day_start_is_midnight_berlin(self):
        expected = int(datetime(2026, 1, 15, 0, 0, tzinfo=BERLIN).timestamp() * 1000)
        self.assertEqual(day_start_ms("2026-01-15"), expected)

    def test_day_end_is_next_midnight_berlin(self):
        expected = int(datetime(2026, 1, 16, 0, 0, tzinfo=BERLIN).timestamp() * 1000)
        self.assertEqual(day_end_ms("2026-01-15"), expected)

    def test_day_end_across_dst_switch(self):
        expected = int(datetime(2026, 3, 29, 0, 0, tzinfo=BERLIN).timestamp() * 1000)
        self.assertEqual(day_end_ms("2026-03-28"), expected)


class FormatPriceTest(unittest.TestCase):
    def test_two_decimals_stripped(self):
        self.assertEqual(format_price(200.29), "200.29")
        self.assertEqual(format_price(189.4), "189.4")
        self.assertEqual(format_price(181.0), "181")

    def test_negative_and_zero(self):
        self.assertEqual(format_price(-12.25), "-12.25")
        self.assertEqual(format_price(0.0), "0")
        self.assertEqual(format_price(-0.0), "0")


class IntervalLabelsTest(unittest.TestCase):
    def test_winter_utc_plus_one(self):
        ms = int(datetime(2026, 1, 15, 10, 0, tzinfo=timezone.utc).timestamp() * 1000)
        self.assertEqual(
            interval_labels(ms), ("2026-01-15 11:00:00", "2026-01-15 11:15:00")
        )

    def test_summer_utc_plus_two(self):
        ms = int(datetime(2026, 7, 15, 10, 0, tzinfo=timezone.utc).timestamp() * 1000)
        self.assertEqual(
            interval_labels(ms), ("2026-07-15 12:00:00", "2026-07-15 12:15:00")
        )


class PriceRowsTest(unittest.TestCase):
    def test_rows_sorted_filtered_and_formatted(self):
        start = day_start_ms("2026-01-05")
        end = day_end_ms("2026-01-05")
        points = {
            MONDAY + QUARTER_MS: 50.5,
            MONDAY: 50.0,
            MONDAY + 3 * QUARTER_MS: -1.25,
            end: 999.0,
            start - QUARTER_MS: 888.0,
        }
        rows = price_rows(points, start, end)
        self.assertEqual([row["Preis_EUR_MWh"] for row in rows], ["50", "50.5", "-1.25"])
        self.assertEqual(rows[0]["Start"], "2026-01-05 01:00:00")
        self.assertEqual(rows[0]["Ende"], "2026-01-05 01:15:00")
        self.assertEqual(list(rows[0].keys()), list(COLUMNS))


class RunEndToEndTest(unittest.TestCase):
    def test_run_writes_csv_from_fake_fetcher(self):
        monday = int(datetime(2026, 1, 5, 0, 0, tzinfo=timezone.utc).timestamp() * 1000)
        series = [[monday + h * 3600 * 1000, 50.0 + h] for h in range(24)]
        series.append([monday + 24 * 3600 * 1000, None])

        def fake_fetch(url):
            if url == index_url():
                return {"timestamps": [monday, monday + WEEK_MS]}
            if url == series_url(REGION_DEFAULT, monday):
                return {"meta_data": {"version": 1}, "series": series}
            raise AssertionError(f"unerwartete URL: {url}")

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "preise.csv"
            rc = run(["--start", "2026-01-05", "--end", "2026-01-05", "--out", str(out)], fetcher=fake_fetch, gap=0)
            self.assertEqual(rc, 0)
            with out.open(newline="") as handle:
                rows = list(csv.DictReader(handle))
        self.assertEqual(rows[0], {"Start": "2026-01-05 01:00:00", "Ende": "2026-01-05 01:15:00", "Preis_EUR_MWh": "50"})
        self.assertEqual(len(rows), 23)
        self.assertEqual(rows[-1]["Start"], "2026-01-05 23:00:00")

    def test_run_skips_404_chunk(self):
        monday = int(datetime(2026, 1, 5, 0, 0, tzinfo=timezone.utc).timestamp() * 1000)
        start = day_start_ms("2026-01-05")
        end = day_end_ms("2026-01-12")

        def fake_fetch(url):
            if url == index_url():
                return {"timestamps": [monday, monday + WEEK_MS]}
            if url == series_url(REGION_DEFAULT, monday):
                raise SmardError(404, "nicht da")
            if url == series_url(REGION_DEFAULT, monday + WEEK_MS):
                return {"series": [[monday + WEEK_MS + QUARTER_MS, 42.0]]}
            raise AssertionError(f"unerwartete URL: {url}")

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "preise.csv"
            rc = run(["--start", "2026-01-05", "--end", "2026-01-12", "--out", str(out)], fetcher=fake_fetch, gap=0)
            self.assertEqual(rc, 0)
            with out.open(newline="") as handle:
                rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["Preis_EUR_MWh"], "42")
        self.assertEqual(start < monday + WEEK_MS + QUARTER_MS < end, True)


if __name__ == "__main__":
    unittest.main()
