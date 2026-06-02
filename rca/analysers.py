from __future__ import annotations

import pandas as pd

# ---------------------------------------------------------------------------
# Column definitions
# ---------------------------------------------------------------------------

APPROVAL_COLS = [
    ("Overall - Generation", "Ad Generation"),
    ("Overall - Approval", "Ad Approvals"),
    ("Overall - Approval %", "Approval Rate"),
    ("Paid Ad BL - Approval", "Paid Ad BL Approvals"),
    ("-Msite Approvals", "Msite Approvals"),
    ("- Android Approval", "Android Approvals"),
    ("- Desktop Approval", "Desktop Approvals"),
    ("- iOS Approval", "iOS Approvals"),
]

DAU_GROUPS: dict[str, list[tuple[str, str]]] = {
    "Core": [
        ("BL_DAU", "BL DAU"),
    ],
    "Platform": [
        ("Desktop_DAU", "Desktop DAU"),
        ("Android_DAU", "Android DAU"),
        ("iOS_DAU", "iOS DAU"),
    ],
    "Channel": [
        ("Notif_DAU", "Notification DAU"),
        ("Notif_DAU_Android", "Notif DAU Android"),
        ("Notif_DAU_IOS", "Notif DAU iOS"),
        ("Whatsapp_DAU", "WhatsApp DAU"),
        ("Email_DAU", "Email DAU"),
    ],
    "Seller Tier": [
        ("Leader_DAU", "Leader DAU"),
        ("Star_DAU", "Star DAU"),
        ("TS_DAU", "TruSeal DAU"),
        ("MDC_DAU", "MDC DAU"),
        ("Export_TS_DAU", "Export TS DAU"),
    ],
    "City Tier": [
        ("Tier_1_City_DAU", "Tier 1 City DAU"),
        ("Tier_2_City_DAU", "Tier 2 City DAU"),
        ("Tier_3_City_DAU", "Tier 3 City DAU"),
    ],
    "State": [
        ("maharashtra_dau", "Maharashtra"),
        ("gujarat_dau", "Gujarat"),
        ("delhi_dau", "Delhi"),
        ("uttar_pradesh_dau", "Uttar Pradesh"),
        ("tamil_nadu_dau", "Tamil Nadu"),
        ("haryana_dau", "Haryana"),
        ("rajasthan_dau", "Rajasthan"),
        ("karnataka_dau", "Karnataka"),
        ("west_bengal_dau", "West Bengal"),
        ("telangana_dau", "Telangana"),
        ("punjab_dau", "Punjab"),
        ("madhya_pradesh_dau", "Madhya Pradesh"),
    ],
    "Sold Tier": [
        ("high_sold_bl_dau", "High Sold DAU"),
        ("med_sold_bl_dau", "Med Sold DAU"),
        ("low_sold_bl_dau", "Low Sold DAU"),
        ("na_sold_bl_dau", "NA Sold DAU"),
    ],
    "Notif by Sold Tier": [
        ("notif_dau_high_sold", "Notif DAU High Sold"),
        ("notif_dau_med_sold", "Notif DAU Med Sold"),
        ("notif_dau_low_sold", "Notif DAU Low Sold"),
        ("notif_dau_na_sold", "Notif DAU NA Sold"),
    ],
}

TRAFFIC_GROUPS: dict[str, list[tuple[str, str]]] = {
    "Transactions": [
        ("BL_Txn", "BL Transactions"),
        ("Desktop_Txn", "Desktop Txn"),
        ("Android_Txn", "Android Txn"),
        ("iOS_Txn", "iOS Txn"),
        ("Notif_Txn", "Notification Txn"),
        ("Notif_Txn_Android", "Notif Txn Android"),
        ("Notif_Txn_IOS", "Notif Txn iOS"),
        ("WA_Txn", "WhatsApp Txn"),
        ("Email_Txn", "Email Txn"),
        ("Leader_Txn", "Leader Txn"),
        ("Star_Txn", "Star Txn"),
        ("TS_Txn", "TruSeal Txn"),
        ("MDC_Txn", "MDC Txn"),
        ("Export_TS_Txn", "Export TS Txn"),
    ],
    "Txn by Sold Tier": [
        ("bl_txn_high_sold", "Txn High Sold"),
        ("bl_txn_med_sold", "Txn Med Sold"),
        ("bl_txn_low_sold", "Txn Low Sold"),
        ("bl_txn_na_sold", "Txn NA Sold"),
    ],
    "Paid Mobile Visitors": [
        ("Paid_Android_App_visitors", "Paid Android App Visitors"),
        ("Paid_Android_BL_visitors", "Paid Android BL Visitors"),
        ("Paid_iOS_App_visitors", "Paid iOS App Visitors"),
        ("Paid_iOS_BL_visitors", "Paid iOS BL Visitors"),
    ],
    "Desktop Traffic": [
        ("Desk Visitors", "Desktop Visitors"),
        ("Desk Visitors- BL", "Desktop BL Visitors"),
        ("Desk Relevant Page views", "Relevant Page Views"),
        ("Desk Relevant Visitors", "Relevant Visitors"),
        ("Desk Recent Page views", "Recent Page Views"),
        ("Desk Recent Visitors", "Recent Visitors"),
        ("Desk Search Page views", "Search Page Views"),
        ("Desk Search Visitors", "Search Visitors"),
        ("Desk Export Page views", "Export Page Views"),
        ("Desk Export Visitors", "Export Visitors"),
    ],
}

PERCENTAGE_COLS = {
    "Overall - Approval %",
    "notif_android_active_user_pct",
    "notif_android_delivery_pct",
    "notif_android_open_pct_del_excl_removed",
    "notif_android_click_to_txn",
    "notif_ios_active_user_pct",
    "notif_ios_delivery_pct",
    "notif_ios_open_pct_del_excl_removed",
    "notif_ios_click_to_txn",
    "notif_delivery_pct",
    "notif_open_pct_del_excl_removed",
    "notif_click_to_txn",
    "Retail %",
    "Tov %",
}


# ---------------------------------------------------------------------------
# Core compute
# ---------------------------------------------------------------------------

def _compute(target_row: pd.Series, comp_df: pd.DataFrame, col: str, display: str) -> dict | None:
    if col not in target_row.index or col not in comp_df.columns:
        return None
    try:
        target_val = target_row[col]
        if pd.isna(target_val):
            return None
        target_val = float(target_val)

        comp_vals = comp_df[col].dropna().astype(float)
        if comp_vals.empty:
            return None

        avg_val = float(comp_vals.mean())
        pct_change = (target_val - avg_val) / avg_val * 100 if avg_val != 0 else 0.0

        day_by_day = []
        for _, row in comp_df.sort_values("Date").iterrows():
            v = row.get(col)
            if pd.isna(v):
                continue
            v = float(v)
            pct_vs = (target_val - v) / v * 100 if v != 0 else 0.0
            day_by_day.append({
                "date": row["Date"].strftime("%d %b"),
                "day": str(row.get("DAY", "")),
                "value": v,
                "pct_vs_target": pct_vs,
            })

        return {
            "col": col,
            "name": display,
            "target_value": target_val,
            "avg_value": avg_val,
            "pct_change": pct_change,
            "dropped": pct_change < 0,
            "is_pct_col": col in PERCENTAGE_COLS,
            "day_by_day": day_by_day,
        }
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Section analysers
# ---------------------------------------------------------------------------

def analyse_approval(target_row: pd.Series, comp_df: pd.DataFrame) -> dict:
    metrics = []
    for col, display in APPROVAL_COLS:
        m = _compute(target_row, comp_df, col, display)
        if m:
            metrics.append(m)
    return {"section": "Approval Analysis", "metrics": metrics}


def analyse_dau(target_row: pd.Series, comp_df: pd.DataFrame) -> dict:
    groups = {}
    for group_name, cols in DAU_GROUPS.items():
        items = []
        for col, display in cols:
            m = _compute(target_row, comp_df, col, display)
            if m:
                items.append(m)
        if items:
            groups[group_name] = items
    return {"section": "DAU Analysis", "groups": groups}


_PAID_VISITOR_COLS = [
    "Paid_Android_App_visitors",
    "Paid_Android_BL_visitors",
    "Paid_iOS_App_visitors",
    "Paid_iOS_BL_visitors",
]
_ANDROID_PAID_COLS = ["Paid_Android_App_visitors", "Paid_Android_BL_visitors"]
_IOS_PAID_COLS = ["Paid_iOS_App_visitors", "Paid_iOS_BL_visitors"]


def _compute_derived_ratio(
    target_row: pd.Series,
    comp_df: pd.DataFrame,
    num_col: str,
    den_cols: list[str],
    display: str,
) -> dict | None:
    present_den = [c for c in den_cols if c in comp_df.columns and c in target_row.index]
    if not present_den or num_col not in target_row.index or num_col not in comp_df.columns:
        return None
    try:
        num_target = float(target_row[num_col])
        if pd.isna(num_target):
            return None
        den_target = sum(
            float(target_row[c]) for c in present_den
            if not pd.isna(target_row[c])
        )
        if den_target == 0:
            return None
        target_val = num_target / den_target

        comp_num = comp_df[num_col].dropna().astype(float)
        comp_den = comp_df[present_den].fillna(0).astype(float).sum(axis=1)
        valid = comp_den > 0
        if not valid.any():
            return None
        comp_ratios = comp_num[valid] / comp_den[valid]
        avg_val = float(comp_ratios.mean())
        if avg_val == 0:
            return None
        pct_change = (target_val - avg_val) / avg_val * 100

        day_by_day = []
        for _, row in comp_df.sort_values("Date").iterrows():
            n_v = row.get(num_col)
            if pd.isna(n_v):
                continue
            d_v = sum(float(row[c]) for c in present_den if not pd.isna(row.get(c, float("nan"))))
            if d_v == 0:
                continue
            v = float(n_v) / d_v
            pct_vs = (target_val - v) / v * 100 if v != 0 else 0.0
            day_by_day.append({
                "date": row["Date"].strftime("%d %b"),
                "day": str(row.get("DAY", "")),
                "value": v,
                "pct_vs_target": pct_vs,
            })

        return {
            "col": f"{num_col}_ratio",
            "name": display,
            "target_value": target_val,
            "avg_value": avg_val,
            "pct_change": pct_change,
            "dropped": pct_change < 0,
            "is_pct_col": False,
            "is_ratio": True,
            "day_by_day": day_by_day,
        }
    except Exception:
        return None


def analyse_traffic(target_row: pd.Series, comp_df: pd.DataFrame) -> dict:
    groups = {}
    for group_name, cols in TRAFFIC_GROUPS.items():
        items = []
        for col, display in cols:
            m = _compute(target_row, comp_df, col, display)
            if m:
                items.append(m)
        if items:
            groups[group_name] = items

    # Derived conversion rate metrics
    conv_items = []
    overall = _compute_derived_ratio(target_row, comp_df, "BL_Txn", _PAID_VISITOR_COLS, "Overall Conversion Rate")
    if overall:
        conv_items.append(overall)
    android = _compute_derived_ratio(target_row, comp_df, "Android_Txn", _ANDROID_PAID_COLS, "Android Conversion Rate")
    if android:
        conv_items.append(android)
    ios = _compute_derived_ratio(target_row, comp_df, "iOS_Txn", _IOS_PAID_COLS, "iOS Conversion Rate")
    if ios:
        conv_items.append(ios)
    if conv_items:
        groups["Conversion Rates"] = conv_items

    return {"section": "Traffic & Transaction Analysis", "groups": groups}


# ---------------------------------------------------------------------------
# Helpers: flatten all metrics to top drops / top rises
# ---------------------------------------------------------------------------

def _flatten_metrics(sections: list[dict]) -> list[dict]:
    flat = []
    for sec in sections:
        if "metrics" in sec:
            flat.extend(sec["metrics"])
        if "groups" in sec:
            for items in sec["groups"].values():
                flat.extend(items)
    return flat


def get_top_drops(sections: list[dict], n: int = 10) -> list[dict]:
    drops = [m for m in _flatten_metrics(sections) if m.get("dropped")]
    drops.sort(key=lambda x: x["pct_change"])
    return drops[:n]


def get_top_rises(sections: list[dict], n: int = 10) -> list[dict]:
    rises = [m for m in _flatten_metrics(sections) if not m.get("dropped") and m.get("pct_change", 0) > 0]
    rises.sort(key=lambda x: x["pct_change"], reverse=True)
    return rises[:n]
