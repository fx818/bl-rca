import re
import warnings
import functools
from datetime import timedelta
from pathlib import Path

import pandas as pd

DATA_PATH = Path(__file__).resolve().parent.parent / "data.xlsx"

_SENTINEL_COLS = ["Date", "BL_Txn", "BL_DAU", "Overall - Approval"]


def _validate_columns(df: pd.DataFrame) -> None:
    missing = [c for c in _SENTINEL_COLS if c not in df.columns]
    if missing:
        warnings.warn(
            f"data.xlsx is missing {len(missing)} expected column(s): {missing}. "
            "Affected metrics will be silently skipped.",
            stacklevel=3,
        )


@functools.lru_cache(maxsize=1)
def load_data() -> pd.DataFrame:
    df = pd.read_excel(DATA_PATH, sheet_name="Sheet2", header=0)
    df.columns = [re.sub(r"\s+", " ", str(c).strip()) for c in df.columns]
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    df = df.dropna(subset=["Date"]).sort_values("Date").reset_index(drop=True)
    _validate_columns(df)
    return df


def reload_data() -> None:
    load_data.cache_clear()


def get_rows(
    target_date: str,
    n_days: int,
    manual_dates: list[str] | None = None,
    dow_normalize: bool = False,
    last_week: bool = False,
):
    df = load_data()
    target_dt = pd.to_datetime(target_date)
    target_rows = df[df["Date"] == target_dt]
    if target_rows.empty:
        lo = df["Date"].min().strftime("%Y-%m-%d")
        hi = df["Date"].max().strftime("%Y-%m-%d")
        raise ValueError(f"Date {target_date} not found in data. Available range: {lo} to {hi}.")
    target_row = target_rows.iloc[0]

    # Confirm the target row has actual metric data, not just a date placeholder
    _check_cols = [c for c in ["BL_DAU", "BL_Txn"] if c in target_row.index]
    if _check_cols and all(pd.isna(target_row[c]) for c in _check_cols):
        df_populated = df[df["BL_DAU"].notna() | df["BL_Txn"].notna()]
        latest = df_populated["Date"].max().strftime("%Y-%m-%d") if not df_populated.empty else "unknown"
        raise ValueError(
            f"No metric data available for {target_date}. "
            f"data.xlsx has not been updated for this date yet. "
            f"Latest date with data: {latest}."
        )

    before_df = df[df["Date"] < target_dt]

    if last_week:
        week_ago_dt = target_dt - timedelta(days=7)
        comparison_df = df[df["Date"] == week_ago_dt].copy()
        if comparison_df.empty:
            raise ValueError(
                f"No data found for {week_ago_dt.strftime('%Y-%m-%d')} (7 days before {target_date}). "
                "Ensure the prior week's data exists in the dataset."
            )
    elif manual_dates:
        manual_dts = pd.to_datetime([d for d in manual_dates if d], errors="coerce").dropna()
        comparison_df = df[df["Date"].isin(manual_dts) & (df["Date"] != target_dt)].copy().sort_values("Date")
    elif dow_normalize:
        dow = target_dt.weekday()
        comparison_df = before_df[before_df["Date"].dt.weekday == dow].tail(n_days).copy()
    else:
        comparison_df = before_df.tail(n_days).copy()

    if comparison_df.empty:
        lo = df["Date"].min().strftime("%Y-%m-%d")
        raise ValueError(
            f"No data exists before {target_date} (earliest date in dataset: {lo}). "
            "Please choose a later target date."
        )

    return target_row, comparison_df
