"""Verify the eight 2025 settlement series offline, without writing price files.

Put q3_forecast_2025_hourly.csv and elering_prices_{ee,fi,lt,lv}_hourly.csv
in one folder. The original data/results and data/processed paths also work.
Run: python -B shift/targets.py INPUT_FOLDER
"""
import argparse
import csv
import hashlib
import io
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

if __package__:
    from .aggregate import PRICE_SHA, ZONES, prices
else:
    from aggregate import PRICE_SHA, ZONES, prices

HOUR = timedelta(hours=1)
SPRING = datetime(2025, 3, 31, tzinfo=timezone.utc)
SUMMER = datetime(2025, 6, 30, tzinfo=timezone.utc)
SPRING_END = SPRING + 2016 * HOUR
SUMMER_END = SUMMER + 2184 * HOUR
EUROPE = ("FR", "ES", "IT_NORD", "PL")
Panel = list[dict[str, str]]
Series = dict[str, dict[datetime, str]]


def _read(folder: Path, data: Series, zone: str | None = None) -> None:
    name = f"elering_prices_{zone.lower()}_hourly.csv" if zone else "q3_forecast_2025_hourly.csv"
    path = folder / name
    if not path.is_file():
        path = folder / "data" / ("processed" if zone else "results") / name
    clock = "time_utc" if zone else "hour_utc"
    fields = [clock, "price"] if zone else [clock, "price", "zone"]
    with path.open(encoding="utf-8-sig", newline="") as src:
        reader = csv.DictReader(src, strict=True)
        if any((reader.fieldnames or []).count(k) != 1 for k in fields):
            raise ValueError(f"{name} must contain exactly one of each column {fields}")
        for row in reader:
            if None in row or any(not (row[k] or "").strip() for k in fields):
                raise ValueError(f"{name} line {reader.line_num} has a malformed row")
            market = zone or row["zone"]
            if zone is None and market not in EUROPE:
                continue  # Exclude other markets and all forecast columns.
            stamp = datetime.fromisoformat(row[clock])
            if stamp.utcoffset() is None:
                raise ValueError(f"{market} requires timezone-aware timestamps")
            stamp = stamp.astimezone(timezone.utc)
            if not (SPRING <= stamp < SPRING_END or SUMMER <= stamp < SUMMER_END):
                continue
            if stamp.minute or stamp.second or stamp.microsecond or stamp in data[market]:
                raise ValueError(f"{market} has a repeated or misaligned hour at {stamp}")
            value = float(row["price"])
            if not math.isfinite(value):
                raise ValueError(f"{market} has a non-finite price at {stamp}")
            data[market][stamp] = str(int(value)) if value.is_integer() else repr(value)


def _panel(data: Series, start: datetime, end: datetime, name: str) -> Panel:
    rows = []
    stamp = start
    while stamp < end:
        row = {"utc": stamp.strftime("%Y-%m-%dT%HZ")}
        for zone in ZONES:
            if stamp not in data[zone]:
                raise ValueError(f"{zone} is missing {row['utc']}")
            row[zone] = data[zone][stamp]
        rows.append(row)
        stamp += HOUR
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=["utc", *ZONES], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    digest = hashlib.sha256(output.getvalue().encode("ascii")).hexdigest()
    if digest != PRICE_SHA[name]:
        raise ValueError(f"{name} differs from the study after normalization (SHA-256 {digest})")
    return rows


def panels(folder: Path) -> tuple[Panel, Panel]:
    """Return spring and summer in UTC order, with the archived CSV string values."""
    data: Series = {z: {} for z in ZONES}
    _read(folder, data)
    for zone in ("EE", "FI", "LT", "LV"):
        _read(folder, data, zone)
    return (_panel(data, SPRING, SPRING_END, "spring8"),
            _panel(data, SUMMER, SUMMER_END, "summer8"))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--compare", type=Path, help="Also compare every cell against archived panels")
    args = cli.parse_args()
    try:
        spring, summer = panels(args.folder)
        if args.compare and (spring != prices(args.compare, "spring8") or
                             summer != prices(args.compare, "summer8")):
            raise ValueError("Archived panel comparison failed")
    except (OSError, ValueError, csv.Error) as error:
        cli.error(str(error))
    print(f"Ready. {len(ZONES)} markets, {len(spring)} spring and {len(summer)} summer hours. "
          "Both SHA-256 checks passed." + (" All cells match." if args.compare else ""))
