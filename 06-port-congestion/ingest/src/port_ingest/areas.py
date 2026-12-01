import json
from dataclasses import dataclass
from pathlib import Path

PORTS_FILE = Path(__file__).resolve().parents[3] / "ports.json"


@dataclass(frozen=True)
class Area:
    code: str
    name: str
    west: float
    south: float
    east: float
    north: float

    def contains(self, lon: float, lat: float) -> bool:
        return self.west <= lon <= self.east and self.south <= lat <= self.north


def load_areas(path: Path = PORTS_FILE) -> list[Area]:
    ports = json.loads(path.read_text(encoding="utf-8"))
    return [Area(code, port["name"], *port["bbox"]) for code, port in ports.items()]


def area_of(areas: list[Area], lon: float, lat: float) -> Area | None:
    return next((area for area in areas if area.contains(lon, lat)), None)
