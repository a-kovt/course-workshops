import json
import sqlite3
import struct
import tempfile
import urllib.request
import zipfile
from contextlib import closing
from pathlib import Path

from port_ingest.areas import Area, area_of

ANCHORAGES_URL = "https://marinecadastre.gov/downloads/data/mc/Anchorage.zip"

SHIP_ANCHORAGES = {"general", "unrestricted", "commercial", "temporary", "quarantine", "emergency"}

WKB_POLYGON = 3
WKB_MULTIPOLYGON = 6

type Ring = list[tuple[float, float]]
type Polygon = list[Ring]


# A GeoPackage geometry is a small header, an optional bounding box, then standard WKB
def geopackage_wkb(blob: bytes) -> bytes:
    if blob[:2] != b"GP":
        msg = "not a GeoPackage geometry"
        raise ValueError(msg)
    envelope = (blob[3] >> 1) & 0b111
    envelope_size = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}[envelope]
    return blob[8 + envelope_size :]


def polygons_from_wkb(wkb: bytes) -> list[Polygon]:
    polygons, _ = _read_geometry(wkb, 0)
    return polygons


def _read_geometry(wkb: bytes, offset: int) -> tuple[list[Polygon], int]:
    order = "<" if wkb[offset] == 1 else ">"
    kind = struct.unpack_from(f"{order}I", wkb, offset + 1)[0] % 1000
    offset += 5

    if kind == WKB_POLYGON:
        polygon, offset = _read_polygon(wkb, offset, order)
        return [polygon], offset
    if kind == WKB_MULTIPOLYGON:
        (count,) = struct.unpack_from(f"{order}I", wkb, offset)
        offset += 4
        polygons = []
        for _ in range(count):
            parts, offset = _read_geometry(wkb, offset)
            polygons += parts
        return polygons, offset

    msg = f"unsupported WKB geometry type {kind}"
    raise ValueError(msg)


def _read_polygon(wkb: bytes, offset: int, order: str) -> tuple[Polygon, int]:
    (rings,) = struct.unpack_from(f"{order}I", wkb, offset)
    offset += 4
    polygon = []
    for _ in range(rings):
        (points,) = struct.unpack_from(f"{order}I", wkb, offset)
        offset += 4
        coordinates = struct.unpack_from(f"{order}{2 * points}d", wkb, offset)
        offset += 16 * points
        polygon.append(list(zip(coordinates[::2], coordinates[1::2], strict=True)))
    return polygon, offset


def anchorage_features(gpkg: Path, areas: list[Area]) -> list[dict]:
    features = []
    with closing(sqlite3.connect(gpkg)) as db:
        rows = db.execute(
            "SELECT anchorageName, anchorageType, location, spatial FROM Anchorage"
        ).fetchall()

    for name, kind, location, blob in rows:
        if (kind or "").lower() not in SHIP_ANCHORAGES:
            continue
        for polygon in polygons_from_wkb(geopackage_wkb(blob)):
            lons = [lon for lon, _ in polygon[0]]
            lats = [lat for _, lat in polygon[0]]
            centre = area_of(areas, sum(lons) / len(lons), sum(lats) / len(lats))
            if centre is None:
                continue
            features.append(
                {
                    "type": "Feature",
                    "properties": {
                        "port": centre.code,
                        "name": name,
                        "type": kind,
                        "location": location,
                    },
                    "geometry": {"type": "Polygon", "coordinates": polygon},
                }
            )
    return features


def build_anchorages(areas: list[Area], output: Path, url: str = ANCHORAGES_URL) -> int:
    with tempfile.TemporaryDirectory() as folder:
        archive = Path(folder) / "Anchorage.zip"
        urllib.request.urlretrieve(url, archive)
        with zipfile.ZipFile(archive) as files:
            gpkg = Path(files.extract("Anchorage.gpkg", folder))
        features = anchorage_features(gpkg, areas)

    collection = {"type": "FeatureCollection", "features": features}
    output.write_text(json.dumps(collection, indent=1) + "\n", encoding="utf-8", newline="\n")
    return len(features)
