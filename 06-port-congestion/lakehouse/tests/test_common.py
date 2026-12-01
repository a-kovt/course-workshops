from datetime import UTC, datetime, timedelta

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

from common import (
    HARD_RULES,
    SOFT_RULES,
    apply_soft,
    assign_port,
    flag_jumps,
    load_ports,
    port_calls,
    split_hard,
    state_of,
    stays,
    wait_model,
)

START = datetime(2021, 9, 1, tzinfo=UTC)


def at(hours: float) -> datetime:
    return START + timedelta(hours=hours)


def test_ports_are_assigned_by_their_boxes(spark: SparkSession) -> None:
    rows = spark.createDataFrame(
        [(47.60, -122.33), (32.03, -80.90), (0.0, 0.0)], "latitude double, longitude double"
    )

    ports = [row.port for row in assign_port(rows, load_ports()).collect()]

    assert ports == ["seattle", "savannah", None]


def test_hard_rules_quarantine_and_soft_rules_null_the_value(spark: SparkSession) -> None:
    rows = spark.createDataFrame(
        [
            ("367000001", at(0), 47.6, -122.3, 5.0, 400.0, 90.0, 200.0, 30.0, 10.0, "seattle"),
            ("12", at(0), 47.6, -122.3, 5.0, 90.0, 90.0, 200.0, 30.0, 10.0, "seattle"),
            ("367000002", at(0), 47.6, -122.3, 102.3, 90.0, 90.0, 200.0, 30.0, 10.0, None),
        ],
        "mmsi string, event_time timestamp, latitude double, longitude double, sog double, "
        "cog double, heading double, length double, width double, draft double, port string",
    )

    good, bad = split_hard(rows, HARD_RULES)
    cleaned = apply_soft(good, SOFT_RULES).first()

    assert {row.mmsi: row.reject_reason for row in bad.collect()} == {
        "12": "valid_mmsi",
        "367000002": "valid_speed,in_a_port",
    }
    assert cleaned.cog is None
    assert cleaned.dq_flags == ["cog"]


def test_a_single_spike_is_a_jump_but_the_track_ends_are_not(spark: SparkSession) -> None:
    track = [(0, 47.60), (0.1, 47.60), (0.2, 48.60), (0.3, 47.60), (0.4, 47.60)]
    rows = spark.createDataFrame(
        [("1", at(h), lat, -122.3) for h, lat in track],
        "mmsi string, event_time timestamp, latitude double, longitude double",
    )

    jumps = [row.is_jump for row in flag_jumps(rows).orderBy("event_time").collect()]

    assert jumps == [False, False, True, False, False]


def positions(spark: SparkSession, track: list[tuple[float, str]]) -> DataFrame:
    rows = [("1", "seattle", at(hours), kind, f"{kind} zone") for hours, kind in track]
    frame = spark.createDataFrame(
        rows, "mmsi string, port string, event_time timestamp, zone_kind string, zone_name string"
    )
    return frame.withColumn("state", state_of(F.col("zone_kind"), F.lit(0.0)))


def test_stays_split_on_state_changes_and_long_silences(spark: SparkSession) -> None:
    track = [(0, "anchorage"), (1, "anchorage"), (2, "anchorage"), (5, "anchorage")]
    track += [(6, "moving"), (7, "berth"), (8, "berth")]

    result = stays(positions(spark, track)).orderBy("start_time").collect()

    assert [(row.state, row.hours) for row in result] == [
        ("anchorage", 2.0),
        ("anchorage", 0.0),
        ("berth", 1.0),
    ]


def test_a_call_waits_from_the_first_anchorage_stay_to_the_berth(spark: SparkSession) -> None:
    track = [(0, "anchorage"), (1, "anchorage"), (2, "anchorage")]
    track += [(10, "anchorage"), (11, "anchorage"), (12, "anchorage")]
    track += [(13, "berth"), (14, "berth"), (15, "berth")]

    call = port_calls(stays(positions(spark, track))).first()

    assert call.waited
    assert call.wait_hours == 13.0
    assert call.berth_hours == 2.0


def test_a_ship_that_goes_straight_to_a_berth_did_not_wait(spark: SparkSession) -> None:
    track = [(0, "berth"), (1, "berth"), (2, "berth")]

    call = port_calls(stays(positions(spark, track))).first()

    assert not call.waited
    assert call.wait_hours == 0.0


def test_a_ship_still_at_anchor_has_no_call_yet(spark: SparkSession) -> None:
    track = [(0, "berth"), (2, "berth"), (5, "anchorage"), (6, "anchorage"), (7, "anchorage")]

    calls = port_calls(stays(positions(spark, track))).collect()

    assert len(calls) == 1
    assert not calls[0].waited


def test_the_wait_model_trains_and_predicts(spark: SparkSession) -> None:
    rows = [
        (port, group, 200.0 + i, 10.0, i % 24, i % 7, float(i % 5), 5.0, float(i % 5) * 2)
        for i in range(60)
        for port, group in [("savannah", "cargo"), ("seattle", "tanker")]
    ]
    calls = spark.createDataFrame(
        rows,
        "port string, vessel_group string, length double, draft double, arrival_hour int, "
        "arrival_weekday int, ships_at_anchor double, recent_median_wait double, label double",
    )

    model = wait_model().fit(calls)
    unseen = (
        calls.limit(1)
        .withColumn("port", F.lit("oakland"))
        .withColumn("draft", F.lit(None).cast("double"))
    )

    assert model.transform(unseen).first().prediction is not None
