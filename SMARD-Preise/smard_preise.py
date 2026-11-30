#!/usr/bin/env python3
"""15-Minuten-Großhandelspreise (Day-Ahead) von SMARD.de als CSV.

SMARD ist die Informationsplattform der Bundesnetzagentur. Die JSON-Schnittstelle
ist offen und braucht keinen API-Key. Zwei Endpunkte:

  Index:     https://www.smard.de/app/chart_data/4169/DE-LU/index_quarterhour.json
  Zeitreihe: https://www.smard.de/app/chart_data/4169/DE-LU/4169_DE-LU_quarterhour_{timestamp}.json

Filter 4169 ist der Marktpreis (Großhandelspreis Day-Ahead) des Marktgebiets
Deutschland/Luxemburg in EUR/MWh. Die Daten liegen in Wochenblöcken (je 672
Viertelstunden ab Montag 0 Uhr UTC); der Index liefert die Start-Timestamps der
Blöcke, die Zeitreihe liefert series: [[ms, wert], ...] mit null für noch nicht
veröffentlichte Werte. Lizenz der Daten: CC BY 4.0 (Bundesnetzagentur).

Aufruf: smard_preise.py [--start JJJJ-MM-TT] [--end JJJJ-MM-TT] [--region DE-LU] [--format csv|json] [--out DATEI].
Beide Daten liegen in Europe/Berlin, das Ende ist einschließlich.
Standard: vor 6 Tagen bis heute, csv in data/grosshandelspreis-15min.csv.
CSV-Spalten: Start, Ende (Europe/Berlin), Preis_EUR_MWh.
--format json schreibt ein JSON-Array [{"Start": ..., "Ende": ..., "Preis_EUR_MWh": 164.69}, ...]
mit dem Preis als Zahl, Standarddatei data/grosshandelspreis-15min.json.

Hinweis: seit dem 01.10.2025 sind es echte Viertelstundenpreise, davor steht in
dieser Reihe der jeweilige Stundenpreis viermal hintereinander.
"""

from __future__ import annotations

import argparse
import csv
import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

BERLIN = ZoneInfo("Europe/Berlin")
ROOT = Path(__file__).resolve().parent
OUT_DIR = ROOT / "data"
CSV_PATH = OUT_DIR / "grosshandelspreis-15min.csv"
JSON_PATH = OUT_DIR / "grosshandelspreis-15min.json"
FORMATS = ("csv", "json")

BASE_URL = "https://www.smard.de/app/chart_data"
FILTER_PREIS = 4169
REGION_DEFAULT = "DE-LU"
RESOLUTION = "quarterhour"
COLUMNS = ("Start", "Ende", "Preis_EUR_MWh")

QUARTER_MS = 15 * 60 * 1000
WEEK_MS = 7 * 24 * 3600 * 1000
DAY_MS = 24 * 3600 * 1000
GAP_SECONDS = 0.2
TIMEOUT = 60
USER_AGENT = "enercast-push smard_preise.py (+https://github.com/flinkebits/enercast-push)"


class SmardError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def log(message: str) -> None:
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    print(f"{stamp} {message}", flush=True)


def midnight_ms(text: str) -> int:
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=BERLIN)
    midnight = parsed.replace(hour=0, minute=0, second=0, microsecond=0)
    return int(midnight.timestamp() * 1000)


def day_start_ms(text: str) -> int:
    return midnight_ms(text)


def day_end_ms(text: str) -> int:
    """0 Uhr des Folgetags (Europe/Berlin): der genannte Tag endet eingeschlossen."""
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=BERLIN)
    midnight = parsed.replace(hour=0, minute=0, second=0, microsecond=0)
    return int((midnight + timedelta(days=1)).timestamp() * 1000)


def today_end_ms() -> int:
    tomorrow = datetime.now(BERLIN).date() + timedelta(days=1)
    return day_end_ms(tomorrow.isoformat())


def default_start_ms() -> int:
    six_days_ago = datetime.now(BERLIN).date() - timedelta(days=6)
    return day_start_ms(six_days_ago.isoformat())


def index_url(region: str = REGION_DEFAULT) -> str:
    return f"{BASE_URL}/{FILTER_PREIS}/{region}/index_{RESOLUTION}.json"


def series_url(region: str, timestamp: int) -> str:
    return f"{BASE_URL}/{FILTER_PREIS}/{region}/{FILTER_PREIS}_{region}_{RESOLUTION}_{timestamp}.json"


def fetch_json(url: str) -> dict:
    request = urllib.request.Request(
        url, headers={"Accept": "application/json", "User-Agent": USER_AGENT}
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            raw = response.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        raise SmardError(exc.code, f"HTTP {exc.code} für {url}") from exc
    except urllib.error.URLError as exc:
        raise SmardError(0, f"Verbindungsfehler für {url}: {exc.reason}") from exc
    except json.JSONDecodeError as exc:
        raise SmardError(0, f"Ungültiges JSON von {url}: {exc}") from exc


def parse_index(body: dict) -> list[int]:
    timestamps = body.get("timestamps") or []
    return sorted(int(ts) for ts in timestamps)


def parse_series(body: dict) -> list[tuple[int, float]]:
    """series: [[ms, wert], ...] ohne die null-Werte (noch nicht veröffentlicht)."""
    series = body.get("series") or []
    return [(int(ms), float(value)) for ms, value in series if value is not None]


def chunks_for_range(timestamps: list[int], start_ms: int, end_ms: int) -> list[int]:
    """Start-Timestamps der Wochenblöcke, die [start_ms, end_ms) schneiden.

    Ein Block läuft bis zum nächsten Index-Timestamp, der letzte eine Woche.
    """
    ordered = sorted(timestamps)
    chunks = []
    for position, ts in enumerate(ordered):
        chunk_end = ordered[position + 1] if position + 1 < len(ordered) else ts + WEEK_MS
        if ts < end_ms and chunk_end > start_ms:
            chunks.append(ts)
    return chunks


def collect(
    fetcher: Callable[[str], dict],
    region: str,
    start_ms: int,
    end_ms: int,
    gap: float = GAP_SECONDS,
) -> dict[int, float]:
    timestamps = parse_index(fetcher(index_url(region)))
    chunks = chunks_for_range(timestamps, start_ms, end_ms)
    log(f"Index {region}: {len(timestamps)} Blöcke, {len(chunks)} im Zeitraum")
    points: dict[int, float] = {}
    for position, ts in enumerate(chunks):
        try:
            body = fetcher(series_url(region, ts))
        except SmardError as exc:
            if exc.status == 404:
                log(f"Block ab {interval_labels(ts)[0]}: 404, übersprungen")
                continue
            raise
        for ms, value in parse_series(body):
            points[ms] = value
        log(f"Block ab {interval_labels(ts)[0]}: {len(parse_series(body))} veröffentlichte Werte")
        if position < len(chunks) - 1 and gap > 0:
            time.sleep(gap)
    return points


def format_price(value: float) -> str:
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return text if text not in ("", "-0") else "0"


def interval_labels(start_ms: int) -> tuple[str, str]:
    start = datetime.fromtimestamp(start_ms / 1000, timezone.utc).astimezone(BERLIN)
    end = start + timedelta(minutes=15)
    pattern = "%Y-%m-%d %H:%M:%S"
    return start.strftime(pattern), end.strftime(pattern)


def price_records(
    points: dict[int, float], start_ms: int, end_ms: int
) -> list[dict[str, object]]:
    records: list[dict[str, object]] = []
    for ms in sorted(points):
        if not start_ms <= ms < end_ms:
            continue
        label_start, label_end = interval_labels(ms)
        records.append({"Start": label_start, "Ende": label_end, "Preis_EUR_MWh": points[ms]})
    return records


def write_csv(records: list[dict[str, object]], path: Path = CSV_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        for record in records:
            row = dict(record)
            row["Preis_EUR_MWh"] = format_price(float(record["Preis_EUR_MWh"]))
            writer.writerow(row)


def write_json(records: list[dict[str, object]], path: Path = JSON_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(records, indent=2, ensure_ascii=False) + "\n")


def default_out_path(fmt: str) -> Path:
    return JSON_PATH if fmt == "json" else CSV_PATH


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="15-Minuten-Großhandelspreise (Day-Ahead) von SMARD.de als CSV, ohne API-Key."
    )
    parser.add_argument(
        "--start",
        help="Startdatum JJJJ-MM-TT (Europe/Berlin), Standard: vor 6 Tagen",
    )
    parser.add_argument(
        "--end",
        help="Enddatum JJJJ-MM-TT einschließlich (Europe/Berlin), Standard: heute",
    )
    parser.add_argument(
        "--region",
        default=REGION_DEFAULT,
        help=f"Marktgebiet/Region, Standard: {REGION_DEFAULT} (z. B. auch DE)",
    )
    parser.add_argument(
        "--format",
        choices=FORMATS,
        default="csv",
        help="Ausgabeformat, Standard: csv",
    )
    parser.add_argument(
        "--out",
        type=Path,
        help=f"Ausgabedatei, Standard: {CSV_PATH} bzw. {JSON_PATH}",
    )
    return parser.parse_args(argv)


def run(argv: list[str] | None = None, fetcher: Callable[[str], dict] | None = None, gap: float = GAP_SECONDS) -> int:
    args = parse_args(argv)
    fetch = fetcher or fetch_json
    end_ms = day_end_ms(args.end) if args.end else today_end_ms()
    start_ms = day_start_ms(args.start) if args.start else default_start_ms()
    if start_ms >= end_ms:
        raise SystemExit(
            f"Start {interval_labels(start_ms)[0]} liegt nicht vor dem Ende {interval_labels(end_ms)[0]}."
        )
    points = collect(fetch, args.region, start_ms, end_ms, gap=gap)
    records = price_records(points, start_ms, end_ms)
    out = args.out or default_out_path(args.format)
    if args.format == "json":
        write_json(records, out)
    else:
        write_csv(records, out)
    log(
        f"{len(records)} Viertelstunden von {interval_labels(start_ms)[0]} "
        f"bis {interval_labels(end_ms)[0]} (exkl.) nach {out} ({args.format})"
    )
    if not records:
        log("Hinweis: keine veröffentlichten Werte im Zeitraum (z. B. nur Zukunft).")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(run())
    except SmardError as exc:
        raise SystemExit(f"SMARD ({exc.status}): {exc}") from exc
