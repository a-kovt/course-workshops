import json
from decimal import Decimal

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

from common import money_total, split_valid, to_quarantine, with_parent

RULES = {"positive": "amount > 0", "has_name": "name IS NOT NULL"}


def test_split_valid_routes_rows_and_names_every_failed_rule(spark: SparkSession) -> None:
    df = spark.createDataFrame(
        [(1, "a", 10), (2, None, 5), (3, "c", -1), (4, None, -1)],
        "id int, name string, amount int",
    )

    good, bad = split_valid(df, RULES)

    assert [row.id for row in good.collect()] == [1]
    failed = {row.id: row["_failed_rules"] for row in bad.collect()}
    assert failed == {2: "has_name", 3: "positive", 4: "positive,has_name"}


def test_a_rule_that_evaluates_to_null_counts_as_failed(spark: SparkSession) -> None:
    df = spark.createDataFrame([(1, "a", None)], "id int, name string, amount int")

    good, bad = split_valid(df, RULES)

    assert good.count() == 0
    assert bad.first()["_failed_rules"] == "positive"


def test_quarantine_keeps_the_row_without_helper_columns(spark: SparkSession) -> None:
    df = spark.createDataFrame([(1, -1, True)], "id int, amount int, _has_parent boolean")
    _, bad = split_valid(df, {"positive": "amount > 0"})

    row = to_quarantine(bad, "orders").first()

    assert row.source_table == "orders"
    assert row.failed_rules == "positive"
    assert json.loads(row.row_json) == {"id": 1, "amount": -1}


def test_with_parent_flags_rows_without_a_parent(spark: SparkSession) -> None:
    children = spark.createDataFrame([(1, 10), (2, 20)], "id int, parent_id int")
    parents = spark.createDataFrame([(10,), (10,)], "parent_id int")

    flagged = with_parent(children, parents, ["parent_id"], "_has_parent")

    assert {row.id: row["_has_parent"] for row in flagged.collect()} == {1: True, 2: False}


def test_money_total_is_exact(spark: SparkSession) -> None:
    df = spark.createDataFrame([(Decimal("0.10"),), (Decimal("0.20"),)], "amount decimal(18,2)")

    assert money_total(df, F.col("amount")) == Decimal("0.3")
    assert money_total(df.limit(0), F.col("amount")) == 0
