import argparse
from datetime import date
from pathlib import Path

from port_ingest.anchorages import build_anchorages
from port_ingest.areas import load_areas
from port_ingest.download import days_between, download_days

WORKSHOP = Path(__file__).resolve().parents[3]


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare NOAA AIS data for the port workshop")
    commands = parser.add_subparsers(dest="command", required=True)

    days = commands.add_parser("days", help="download days and keep the port areas")
    days.add_argument("start", type=date.fromisoformat)
    days.add_argument("end", type=date.fromisoformat)
    days.add_argument("--workers", type=int, default=4)
    days.add_argument("--out", type=Path, default=WORKSHOP / "data" / "raw")

    anchorages = commands.add_parser("anchorages", help="extract official anchorage polygons")
    anchorages.add_argument("--out", type=Path, default=WORKSHOP / "zones" / "anchorages.geojson")

    args = parser.parse_args()
    areas = load_areas()

    if args.command == "anchorages":
        count = build_anchorages(areas, args.out)
        print(f"{count} anchorage polygons -> {args.out}")
        return

    for result in download_days(days_between(args.start, args.end), areas, args.out, args.workers):
        print(f"{result.day}  {result.status:<10} {result.rows_kept:>9,} of {result.rows_read:,}")


if __name__ == "__main__":
    main()
