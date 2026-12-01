import csv
import gzip
import hashlib
import io
import json
import urllib.error
import urllib.request
from collections.abc import Iterable, Iterator
from compression import zstd
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from http import HTTPStatus
from pathlib import Path

from port_ingest.areas import Area, area_of

NOAA_DAY = "https://noaaocm.blob.core.windows.net/ais/csv2/csv{year}/ais-{day}.csv.zst"
COLUMNS = [
    "mmsi",
    "base_date_time",
    "longitude",
    "latitude",
    "sog",
    "cog",
    "heading",
    "vessel_name",
    "imo",
    "call_sign",
    "vessel_type",
    "status",
    "length",
    "width",
    "draft",
    "cargo",
    "transceiver",
]
MANIFEST = "manifest.json"


@dataclass(frozen=True)
class DayResult:
    day: str
    status: str
    rows_read: int = 0
    rows_kept: int = 0
    file: str = ""
    bytes: int = 0
    sha256: str = ""


def day_url(day: date) -> str:
    return NOAA_DAY.format(year=day.year, day=day.isoformat())


def days_between(start: date, end: date) -> list[date]:
    return [start + timedelta(days=offset) for offset in range((end - start).days + 1)]


def keep_positions(
    rows: Iterable[list[str]], areas: list[Area], minutes: int = 5
) -> Iterator[list[str]]:
    seen: set[tuple[str, str, int]] = set()
    for row in rows:
        mmsi, moment, lon, lat = row[0], row[1], row[2], row[3]
        try:
            inside = area_of(areas, float(lon), float(lat)) is not None
        except ValueError:
            continue
        if not inside:
            continue

        slot = (mmsi, moment[:13], int(moment[14:16]) // minutes)
        if slot not in seen:
            seen.add(slot)
            yield row


def download_day(day: date, areas: list[Area], folder: Path, minutes: int = 5) -> DayResult:
    target = folder / f"ais-{day.isoformat()}.csv.gz"
    if target.exists():
        return _result(day, "skipped", target)

    partial = target.with_suffix(".part")
    read = kept = 0

    def counting(rows: Iterable[list[str]]) -> Iterator[list[str]]:
        nonlocal read
        for row in rows:
            read += 1
            yield row

    try:
        with (
            urllib.request.urlopen(day_url(day), timeout=120) as response,
            zstd.ZstdFile(response) as compressed,
            io.TextIOWrapper(compressed, encoding="utf-8", newline="") as text,
            gzip.open(partial, "wt", encoding="utf-8", newline="") as output,
        ):
            reader = csv.reader(text)
            header = next(reader)
            if header != COLUMNS:
                msg = f"{day}: unexpected columns {header}"
                raise ValueError(msg)

            writer = csv.writer(output, lineterminator="\n")
            writer.writerow(header)
            for row in keep_positions(counting(reader), areas, minutes):
                writer.writerow(row)
                kept += 1
    except urllib.error.HTTPError as error:
        partial.unlink(missing_ok=True)
        if error.code == HTTPStatus.NOT_FOUND:
            return DayResult(day.isoformat(), "missing")
        raise

    partial.replace(target)
    return _result(day, "downloaded", target, read, kept)


def _result(day: date, status: str, path: Path, read: int = 0, kept: int = 0) -> DayResult:
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return DayResult(day.isoformat(), status, read, kept, path.name, path.stat().st_size, digest)


def download_days(
    days: list[date], areas: list[Area], folder: Path, workers: int = 4
) -> list[DayResult]:
    folder.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(lambda day: download_day(day, areas, folder), days))
    write_manifest(folder, results)
    return results


def write_manifest(folder: Path, results: list[DayResult]) -> None:
    path = folder / MANIFEST
    files = json.loads(path.read_text(encoding="utf-8"))["files"] if path.exists() else {}
    for result in results:
        if result.file:
            known = files.get(result.file, {})
            entry = asdict(result)
            if result.status == "skipped":
                entry |= {key: known[key] for key in ("rows_read", "rows_kept") if key in known}
            files[result.file] = entry

    content = {"files": dict(sorted(files.items()))}
    path.write_text(json.dumps(content, indent=1) + "\n", encoding="utf-8", newline="\n")
