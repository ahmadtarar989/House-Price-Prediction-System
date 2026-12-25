"""
analysis.py - Structured EDA
Compatible with local Python and Streamlit Cloud.
Each EDA function returns: question, table, figure, finding.
"""

import numpy as np
import pandas as pd
from matplotlib.figure import Figure

from config import PROCESSED_CSV, TARGET
from utils import iqr_bounds

BLUE = "#1d4f7a"
MIN_GROUP = 5


def load_clean_data():
    """Load the ETL-cleaned CSV while preserving identifier columns as text."""
    path = PROCESSED_CSV

    if not path.exists():
        raise FileNotFoundError(
            f"Cleaned CSV not found at: {path}. Run the ETL pipeline first."
        )

    # Read IDs as strings so values such as 9169600135 are never inferred as integers.
    df = pd.read_csv(
        path,
        dtype={"id": "string", "zip_code": "string"},
        low_memory=False
    )

    if df.empty:
        raise ValueError("The cleaned CSV exists but contains no rows.")

    # Parse dates only when the column is present; invalid dates become NaT.
    if "listed_date" in df.columns:
        df["listed_date"] = pd.to_datetime(
            df["listed_date"], errors="coerce"
        )

    # Convert numeric columns safely in case CSV inference differs between
    # local Python and Streamlit Cloud.
    numeric_columns = [
        TARGET, "square_footage", "bedrooms", "bathrooms",
        "year_built", "lot_size", "price_per_sqft"
    ]
    for column in numeric_columns:
        if column in df.columns:
            df[column] = pd.to_numeric(df[column], errors="coerce")

    # Keep identifier columns consistently textual, including after reload.
    for column in ("id", "zip_code"):
        if column in df.columns:
            df[column] = df[column].astype("string").str.strip()

    return df


def _require_columns(df, columns):
    missing = [column for column in columns if column not in df.columns]
    if missing:
        raise ValueError(
            "EDA cannot run because these required columns are missing: "
            + ", ".join(missing)
        )


def _valid_numeric(df, column):
    _require_columns(df, [column])
    values = pd.to_numeric(df[column], errors="coerce")
    values = values.replace([np.inf, -np.inf], np.nan).dropna()
    if values.empty:
        raise ValueError(f"Column '{column}' has no valid numeric values.")
    return values


def _result(question, table, fig, finding):
    return {
        "question": question,
        "table": table,
        "figure": fig,
        "finding": finding
    }


def _bar(series, xlabel="", ylabel="", horizontal=False, figsize=(7, 4)):
    fig = Figure(figsize=figsize)
    ax = fig.subplots()

    if series is None or len(series) == 0:
        ax.text(0.5, 0.5, "No data available", ha="center", va="center")
        ax.set_axis_off()
    elif horizontal:
        ax.barh(series.index.astype(str), series.values, color=BLUE)
        ax.set_xlabel(ylabel)
    else:
        ax.bar(series.index.astype(str), series.values, color=BLUE)
        ax.set_xlabel(xlabel)
        ax.set_ylabel(ylabel)

    fig.tight_layout()
    return fig


def q_price_distribution(df):
    prices = _valid_numeric(df, TARGET)
    stats = prices.describe().round(0).to_frame("price")
    mean = float(prices.mean())
    median = float(prices.median())
    skew = float(prices.skew()) if len(prices) > 2 else 0.0

    fig = Figure(figsize=(7, 4))
    ax = fig.subplots()
    ax.hist(prices, bins=min(40, max(5, len(prices))), color=BLUE)
    ax.axvline(median, color="orange", label=f"median {median:,.0f}")
    ax.axvline(mean, color="red", label=f"mean {mean:,.0f}")
    ax.set_xlabel("price")
    ax.set_ylabel("listings")
    ax.legend()
    fig.tight_layout()

    shape = (
        "right-skewed (a few very expensive homes)"
        if skew > 0.5 else "fairly symmetric or not strongly right-skewed"
    )
    return _result(
        "What does the price distribution look like?",
        stats,
        fig,
        f"The mean (${mean:,.0f}) is "
        f"{'above' if mean > median else 'below or equal to'} "
        f"the median (${median:,.0f}); skewness is {skew:.2f}, "
        f"so the distribution is {shape}."
    )


def q_size_vs_price(df):
    _require_columns(df, ["square_footage", TARGET])
    data = df[["square_footage", TARGET]].apply(
        pd.to_numeric, errors="coerce"
    ).replace([np.inf, -np.inf], np.nan).dropna()

    if data.empty:
        raise ValueError("No valid square_footage and price values are available.")

    corr = data.corr().round(3)
    r = float(corr.loc["square_footage", TARGET])

    fig = Figure(figsize=(7, 4))
    ax = fig.subplots()
    ax.scatter(data["square_footage"], data[TARGET],
               s=8, alpha=0.4, color=BLUE)
    ax.set_xlabel("square_footage")
    ax.set_ylabel("price")
    fig.tight_layout()

    strength = (
        "strong" if abs(r) >= 0.7
        else "moderate" if abs(r) >= 0.4
        else "weak"
    )
    direction = "positive" if r > 0 else "negative" if r < 0 else "no"
    return _result(
        "Does a bigger home cost more?",
        corr,
        fig,
        f"Correlation between square_footage and price is {r:.2f}, "
        f"a {strength} {direction} linear relationship."
    )


def q_type_vs_price(df):
    _require_columns(df, ["property_type", TARGET])
    data = df[["property_type", TARGET]].copy()
    data[TARGET] = pd.to_numeric(data[TARGET], errors="coerce")
    data = data.dropna()

    if data.empty:
        raise ValueError("No valid property_type and price values are available.")

    g = data.groupby("property_type")[TARGET].agg(
        ["median", "count"]
    ).sort_values("median", ascending=False)

    eligible = g[g["count"] >= MIN_GROUP]
    if not eligible.empty:
        g = eligible

    fig = _bar(g["median"], ylabel="median price", horizontal=True)
    highest = g.iloc[0]
    lowest = g.iloc[-1]

    return _result(
        "Which property type has the highest median price?",
        g.round(0),
        fig,
        f"{g.index[0]} has the highest median price "
        f"(${highest['median']:,.0f}, {int(highest['count'])} listings); "
        f"{g.index[-1]} has the lowest "
        f"(${lowest['median']:,.0f})."
    )


def q_zip_vs_price(df):
    _require_columns(df, ["zip_code", TARGET])
    data = df[["zip_code", TARGET]].copy()
    data[TARGET] = pd.to_numeric(data[TARGET], errors="coerce")
    data["zip_code"] = data["zip_code"].astype("string").str.strip()
    data = data.dropna()

    if data.empty:
        raise ValueError("No valid zip_code and price values are available.")

    g = data.groupby("zip_code")[TARGET].agg(["median", "count"])
    eligible = g[g["count"] >= MIN_GROUP]
    if not eligible.empty:
        g = eligible

    g = g.sort_values("median", ascending=False)
    top = g.head(10)
    chart_data = top["median"].iloc[::-1]
    fig = _bar(chart_data, ylabel="median price", horizontal=True)

    return _result(
        f"Which zip codes are the most expensive? (at least {MIN_GROUP} listings when available)",
        top.round(0),
        fig,
        f"Zip code {g.index[0]} has the highest median price "
        f"(${g['median'].iloc[0]:,.0f}); zip code {g.index[-1]} "
        f"has the lowest (${g['median'].iloc[-1]:,.0f})."
    )


def q_bedrooms_vs_price(df):
    _require_columns(df, ["bedrooms", TARGET])
    data = df[["bedrooms", TARGET]].copy()
    data["bedrooms"] = pd.to_numeric(data["bedrooms"], errors="coerce")
    data[TARGET] = pd.to_numeric(data[TARGET], errors="coerce")
    data = data.dropna()

    if data.empty:
        raise ValueError("No valid bedroom and price values are available.")

    g = data.groupby("bedrooms")[TARGET].agg(["median", "count"])
    eligible = g[g["count"] >= MIN_GROUP]
    if not eligible.empty:
        g = eligible
    g = g.sort_index()

    fig = _bar(g["median"], xlabel="bedrooms", ylabel="median price")

    return _result(
        "How does the number of bedrooms affect the median price?",
        g.round(0),
        fig,
        f"Median price goes from ${g['median'].iloc[0]:,.0f} "
        f"at {g.index[0]} bedrooms to ${g['median'].iloc[-1]:,.0f} "
        f"at {g.index[-1]} bedrooms."
    )


def q_outliers(df):
    prices = _valid_numeric(df, TARGET)

    lower, upper = iqr_bounds(prices.to_numpy())
    mask = (prices < lower) | (prices > upper)
    count = int(mask.sum())
    percent = float(mask.mean() * 100)

    table = pd.DataFrame({
        "lower_limit": [round(float(lower))],
        "upper_limit": [round(float(upper))],
        "outliers": [count],
        "percent": [round(percent, 2)]
    })

    fig = Figure(figsize=(7, 3))
    ax = fig.subplots()
    ax.boxplot(prices, vert=False, flierprops={"markersize": 3})
    ax.set_xlabel("price")
    ax.set_yticks([])
    fig.tight_layout()

    return _result(
        "Are there price outliers?",
        table,
        fig,
        f"{count} listings ({percent:.1f}%) are outside the IQR limits "
        f"(${float(lower):,.0f} to ${float(upper):,.0f}). "
        "They are retained for analysis rather than automatically removed."
    )


EDA_QUESTIONS = [
    q_price_distribution,
    q_size_vs_price,
    q_type_vs_price,
    q_zip_vs_price,
    q_bedrooms_vs_price,
    q_outliers
]


def run_eda(df=None):
    """Run every EDA question and return a list of result dictionaries."""
    data = load_clean_data() if df is None else df.copy()

    if data.empty:
        raise ValueError("There is no data available to run EDA.")

    results = []
    for question_function in EDA_QUESTIONS:
        results.append(question_function(data))
    return results


def data_summary(df):
    """Quick overview used at the top of the EDA page."""
    if df is None:
        raise ValueError("data_summary received no dataframe.")

    return {
        "rows": int(df.shape[0]),
        "columns": int(df.shape[1]),
        "missing": int(df.isnull().sum().sum()),
        "duplicates": int(df.duplicated().sum())
    }
