import gzip
import hashlib
from pathlib import Path

import joblib
import mlflow
import numpy as np
import pandas as pd
import pytest

import price_model
from common import check_download, latest_listings_url, listings_url, load_cities
from price_model import (
    FLAGS,
    INPUT,
    NUMERIC,
    RARE,
    categories_of,
    features,
    fit,
    input_profile,
    input_shift,
    predict,
)


@pytest.fixture
def rows() -> pd.DataFrame:
    rng = np.random.default_rng(7)
    size = 400
    data = pd.DataFrame({column: rng.random(size) for column in NUMERIC})
    data[FLAGS] = rng.integers(0, 2, (size, len(FLAGS))).astype(float)
    data["room_type"] = rng.choice(["Entire home/apt", "Private room"], size)
    data["property_type"] = rng.choice(["Rental unit"] * 50 + ["Boat"], size)
    data["accommodates"] = rng.integers(1, 7, size)
    data["city_median"] = 100.0
    data["price"] = 40 + 25 * data["accommodates"] + rng.normal(0, 5, size)
    return data


def test_rare_property_types_become_other(rows: pd.DataFrame) -> None:
    categories = categories_of(rows, min_count=30)

    assert categories["property_type"] == sorted(["Rental unit", RARE])
    assert set(features(rows, categories)["property_type"].unique()) == {"Rental unit", RARE}


def test_relative_model_scales_with_the_city_median(rows: pd.DataFrame) -> None:
    categories = categories_of(rows)
    model = fit(rows, categories, relative=True)

    cheap = predict(model, rows, categories, relative=True)
    expensive = predict(model, rows.assign(city_median=200.0), categories, relative=True)

    assert np.allclose(expensive, 2 * cheap)


def test_registered_model_predicts_like_the_trained_one(rows: pd.DataFrame, tmp_path: Path) -> None:
    categories = categories_of(rows)
    model = fit(rows, categories, relative=False)
    artifact = tmp_path / "model.joblib"
    joblib.dump({"model": model, "categories": categories, "relative": False}, artifact)

    mlflow.set_tracking_uri(f"sqlite:///{tmp_path / 'mlflow.db'}")
    experiment = mlflow.create_experiment("test", artifact_location=(tmp_path / "runs").as_uri())
    with mlflow.start_run(experiment_id=experiment):
        info = mlflow.pyfunc.log_model(
            name="model",
            python_model=price_model.__file__,
            artifacts={"model": str(artifact)},
        )

    loaded = mlflow.pyfunc.load_model(info.model_uri)
    expected = predict(model, rows, categories, relative=False)
    assert np.allclose(loaded.predict(rows[INPUT]), expected)


def test_latest_listings_url_picks_the_newest_snapshot() -> None:
    base = "https://data.insideairbnb.com/spain/comunidad-de-madrid/madrid"
    page = (
        f'<a href="{base}/2026-06-12/data/listings.csv.gz">'
        f'<a href="{base}/2026-09-17/data/listings.csv.gz">'
        '<a href="https://data.insideairbnb.com/spain/catalonia/barcelona/2026-09-17/data/listings.csv.gz">'
    )

    path = "spain/comunidad-de-madrid/madrid"
    assert latest_listings_url(page, path) == f"{base}/2026-09-17/data/listings.csv.gz"
    with pytest.raises(LookupError):
        latest_listings_url(page, "portugal/lisbon/lisbon")


def test_cities_file_has_training_cities_and_one_new_city() -> None:
    roles = [settings["role"] for settings in load_cities().values()]

    assert roles.count("new") == 1
    assert roles.count("training") >= 1


def test_input_shift_finds_values_the_model_has_not_seen(rows: pd.DataFrame) -> None:
    profile = input_profile(rows)
    new_city = rows.assign(accommodates=100, room_type="Houseboat")

    shift = input_shift(new_city, profile)

    assert shift["accommodates"] == 1.0
    assert shift["room_type"] == 1.0
    assert input_shift(rows, profile)["accommodates"] < 0.05


def test_check_download_rejects_html_and_wrong_checksums(tmp_path: Path) -> None:
    archive = tmp_path / "listings.csv.gz"
    archive.write_bytes(gzip.compress(b"id,price\n1,100\n"))
    good = hashlib.sha256(archive.read_bytes()).hexdigest()
    page = tmp_path / "error.html"
    page.write_text("<html>blocked</html>")

    check_download(archive, good)
    with pytest.raises(ValueError, match="sha256"):
        check_download(archive, "0" * 64)
    with pytest.raises(ValueError, match="not a gzip"):
        check_download(page)


def test_pinned_snapshots_build_the_download_link() -> None:
    madrid = load_cities()["madrid"]

    url = listings_url(madrid["path"], madrid["snapshot"])

    assert url.endswith(f"/madrid/{madrid['snapshot']}/data/listings.csv.gz")
    assert len(madrid["sha256"]) == 64
