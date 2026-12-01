import json
import struct
from datetime import date
from pathlib import Path

from port_ingest.anchorages import geopackage_wkb, polygons_from_wkb
from port_ingest.areas import Area, area_of, load_areas
from port_ingest.download import DayResult, day_url, days_between, keep_positions, write_manifest

AREA = Area("test", "Test", -81.2, 31.8, -80.5, 32.2)


def row(mmsi: str, moment: str, lon: str = "-81.0", lat: str = "32.0") -> list[str]:
    return [mmsi, moment, lon, lat, *[""] * 13]


def test_positions_outside_the_areas_are_dropped() -> None:
    rows = [row("1", "2021-09-01 00:00:00"), row("2", "2021-09-01 00:00:00", lon="-70.0")]

    assert [r[0] for r in keep_positions(rows, [AREA])] == ["1"]


def test_one_position_per_ship_and_five_minutes() -> None:
    rows = [
        row("1", "2021-09-01 00:00:00"),
        row("1", "2021-09-01 00:04:59"),
        row("1", "2021-09-01 00:05:00"),
        row("2", "2021-09-01 00:01:00"),
        row("1", "2021-09-01 01:00:00"),
    ]

    kept = [(r[0], r[1]) for r in keep_positions(rows, [AREA])]

    assert kept == [
        ("1", "2021-09-01 00:00:00"),
        ("1", "2021-09-01 00:05:00"),
        ("2", "2021-09-01 00:01:00"),
        ("1", "2021-09-01 01:00:00"),
    ]


def test_broken_coordinates_are_skipped() -> None:
    assert list(keep_positions([row("1", "2021-09-01 00:00:00", lon="")], [AREA])) == []


def test_the_workshop_ports_load() -> None:
    areas = load_areas()

    assert {area.code for area in areas} == {"savannah", "oakland", "seattle"}
    seattle = area_of(areas, -122.33, 47.60)
    assert seattle is not None
    assert seattle.code == "seattle"
    assert area_of(areas, 0.0, 0.0) is None


def test_days_and_urls() -> None:
    days = days_between(date(2021, 9, 1), date(2021, 9, 3))

    assert len(days) == 3
    assert day_url(days[0]).endswith("/csv2021/ais-2021-09-01.csv.zst")


def test_geopackage_multipolygon_is_read() -> None:
    ring = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 0.0)]
    polygon = struct.pack("<BII", 1, 3, 1) + struct.pack("<I", len(ring))
    polygon += b"".join(struct.pack("<dd", *point) for point in ring)
    multipolygon = struct.pack("<BII", 1, 6, 1) + polygon
    # Header with flags for a little-endian geometry and a bounding box of four doubles
    blob = b"GP\x00\x03" + struct.pack("<i", 4269) + struct.pack("<4d", 0, 1, 0, 1) + multipolygon

    assert polygons_from_wkb(geopackage_wkb(blob)) == [[ring]]


def test_manifest_keeps_counts_of_skipped_days(tmp_path: Path) -> None:
    first = DayResult("2021-09-01", "downloaded", 100, 10, "ais-2021-09-01.csv.gz", 5, "abc")
    write_manifest(tmp_path, [first])
    write_manifest(tmp_path, [DayResult("2021-09-01", "skipped", 0, 0, first.file, 5, "abc")])

    entry = json.loads((tmp_path / "manifest.json").read_text())["files"][first.file]
    assert (entry["status"], entry["rows_kept"]) == ("skipped", 10)
