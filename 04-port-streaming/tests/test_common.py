from datetime import UTC, datetime

from pyspark.sql import DataFrame, SparkSession

from common import PORT_LIST, locate

TIME = datetime(2026, 3, 2, tzinfo=UTC)


def ports(spark: SparkSession) -> DataFrame:
    return spark.createDataFrame(
        [(p.name, *p.berth, *p.anchorage) for p in PORT_LIST],
        "port string, berth_lat double, berth_lon double, "
        "anchorage_lat double, anchorage_lon double",
    )


def positions(spark: SparkSession, rows: list[tuple[float, float, float]]) -> DataFrame:
    return spark.createDataFrame(
        [(f"ship-{i}", TIME, lat, lon, speed) for i, (lat, lon, speed) in enumerate(rows)],
        "vessel_id string, event_time timestamp, latitude double, longitude double, "
        "speed_knots double",
    )


def test_stopped_ships_are_placed_at_berths_and_anchorages(spark: SparkSession) -> None:
    rotterdam = PORT_LIST[0]
    rows = [(*rotterdam.berth, 0.0), (*rotterdam.anchorage, 0.2)]

    located = locate(positions(spark, rows), ports(spark)).orderBy("vessel_id").collect()

    assert [(row.port, row.zone) for row in located] == [
        ("Rotterdam", "berth"),
        ("Rotterdam", "anchorage"),
    ]


def test_moving_ships_and_ships_at_sea_are_left_out(spark: SparkSession) -> None:
    rotterdam = PORT_LIST[0]
    rows = [(*rotterdam.anchorage, 12.0), (50.0, 0.0, 0.0)]

    assert locate(positions(spark, rows), ports(spark)).count() == 0
