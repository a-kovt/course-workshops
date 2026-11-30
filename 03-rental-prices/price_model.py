import joblib
import mlflow
import numpy as np
import pandas as pd
from mlflow.models import set_model
from sklearn.ensemble import HistGradientBoostingRegressor

NUMERIC = [
    "accommodates",
    "bedrooms",
    "beds",
    "bathrooms",
    "minimum_nights",
    "availability_365",
    "amenities_count",
    "reviews",
    "reviews_last_year",
    "rating",
    "rating_location",
    "host_listings",
    "distance_to_centre_km",
]
FLAGS = [
    "bathroom_shared",
    "long_stay",
    "has_reviews",
    "superhost",
    "has_kitchen",
    "has_washer",
    "has_air_conditioning",
    "has_heating",
    "has_wifi",
    "has_elevator",
    "has_balcony",
    "has_workspace",
    "has_parking",
]
CATEGORICAL = ["room_type", "property_type"]
INPUT = [*NUMERIC, *FLAGS, *CATEGORICAL, "city_median"]
RARE = "other"


def categories_of(rows: pd.DataFrame, min_count: int = 30) -> dict[str, list[str]]:
    counts = rows["property_type"].value_counts()
    return {
        "room_type": sorted(rows["room_type"].dropna().unique()),
        "property_type": sorted([*counts[counts >= min_count].index, RARE]),
    }


def input_profile(rows: pd.DataFrame) -> dict[str, dict]:
    numeric = rows[NUMERIC].quantile([0.01, 0.99])
    return {
        "ranges": {column: tuple(numeric[column]) for column in NUMERIC},
        "seen": {column: sorted(rows[column].dropna().unique()) for column in CATEGORICAL},
    }


# Share of values the model has not seen in training: numbers outside the 1st-99th percentile of
# the training rows, categories that never occurred there
def input_shift(rows: pd.DataFrame, profile: dict[str, dict]) -> pd.Series:
    shift = {
        column: rows[column].dropna().between(low, high).eq(False).mean()
        for column, (low, high) in profile["ranges"].items()
    }
    shift |= {
        column: (~rows[column].dropna().isin(values)).mean()
        for column, values in profile["seen"].items()
    }
    return pd.Series(shift, name="unseen_share").fillna(0.0).sort_values(ascending=False)


def features(rows: pd.DataFrame, categories: dict[str, list[str]]) -> pd.DataFrame:
    x = rows[[*NUMERIC, *FLAGS, *CATEGORICAL]].copy()
    x[FLAGS] = x[FLAGS].astype("float")
    known = x["property_type"].isin(categories["property_type"])
    x["property_type"] = x["property_type"].where(known, RARE)

    # The same categories in training and prediction, so codes mean the same thing
    for column, values in categories.items():
        x[column] = pd.Categorical(x[column], categories=values)
    return x


def fit(
    rows: pd.DataFrame, categories: dict[str, list[str]], *, relative: bool
) -> HistGradientBoostingRegressor:
    target = rows["price"] / rows["city_median"] if relative else rows["price"]
    model = HistGradientBoostingRegressor(
        loss="absolute_error", categorical_features="from_dtype", max_iter=500, random_state=7
    )
    return model.fit(features(rows, categories), np.log(target))


def predict(
    model: HistGradientBoostingRegressor,
    rows: pd.DataFrame,
    categories: dict[str, list[str]],
    *,
    relative: bool,
) -> np.ndarray:
    price = np.exp(model.predict(features(rows, categories)))
    return price * rows["city_median"].to_numpy() if relative else price


# Loaded by MLflow from this file. The fitted model and its settings come from the artifact.
class PriceModel(mlflow.pyfunc.PythonModel):
    def load_context(self, context: mlflow.pyfunc.PythonModelContext) -> None:
        saved = joblib.load(context.artifacts["model"])
        self.model = saved["model"]
        self.categories = saved["categories"]
        self.relative = saved["relative"]

    def predict(self, model_input: pd.DataFrame, params: dict | None = None) -> np.ndarray:  # noqa: ARG002
        return predict(self.model, model_input, self.categories, relative=self.relative)


set_model(PriceModel())
