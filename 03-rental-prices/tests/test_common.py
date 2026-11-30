from datetime import date

import pytest
from pyspark.sql import SparkSession
from pyspark.sql import functions as F

from common import distance_km, for_snapshot, split_valid


def test_split_valid_names_the_failed_rules(spark: SparkSession) -> None:
    df = spark.createDataFrame([(1, 2), (None, 0)], "listing_id long, accommodates int")
    rules = {"has_id": "listing_id IS NOT NULL", "has_guests": "accommodates >= 1"}

    good, bad = split_valid(df, rules)

    assert good.count() == 1
    assert bad.first().failed_rules == "has_id,has_guests"


def test_for_snapshot_keeps_one_city_and_date(spark: SparkSession) -> None:
    df = spark.createDataFrame(
        [("madrid", date(2026, 9, 1)), ("madrid", date(2026, 6, 1)), ("lisbon", date(2026, 9, 1))],
        "city string, snapshot_date date",
    )

    assert for_snapshot(df, "madrid", date(2026, 9, 1)).count() == 1


def test_distance_between_madrid_and_barcelona(spark: SparkSession) -> None:
    df = spark.createDataFrame(
        [(40.4168, -3.7038, 41.3874, 2.1686)], "a double, b double, c double, d double"
    )

    km = df.select(distance_km(F.col("a"), F.col("b"), F.col("c"), F.col("d"))).first()[0]

    assert km == pytest.approx(505, abs=5)
