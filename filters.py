import re
import pandas as pd


def _filter_by_tokens(
    df: pd.DataFrame,
    column: str,
    selected: list[str],
    delimiter: str = "|",
    exact_token: bool = True,
) -> pd.Series:
    """Returns a boolean mask for rows matching any selected value in a delimited column."""
    if not selected or column not in df.columns:
        return pd.Series(True, index=df.index)

    escaped = [re.escape(s.strip()) for s in selected if s.strip()]
    if not escaped:
        return pd.Series(True, index=df.index)

    sep = re.escape(delimiter)
    if exact_token:
        pattern = rf"(?:^|{sep})\s*(?:{'|'.join(escaped)})\s*(?:{sep}|$)"
    else:
        pattern = rf"(?:^|{sep}|,)\s*(?:{'|'.join(escaped)})\s*(?:{sep}|,|$)"

    return df[column].fillna("").astype(str).str.contains(pattern, case=False, regex=True)


def _filter_by_intervention_types(
    df: pd.DataFrame,
    selected: list[str] | None,
    delimiter: str = "|",
) -> pd.Series:
    """Matches rows that have at least one intervention with a selected 'TYPE: Name' prefix."""
    if not selected or "Interventions" not in df.columns:
        return pd.Series(True, index=df.index)

    wanted = {s.strip().upper() for s in selected if s and s.strip()}
    if not wanted:
        return pd.Series(True, index=df.index)

    def _row_matches(cell) -> bool:
        if pd.isna(cell):
            return False
        for item in str(cell).split(delimiter):
            item = item.strip()
            if ":" in item:
                prefix = item.split(":", 1)[0].strip().upper()
                if prefix in wanted:
                    return True
        return False

    return df["Interventions"].apply(_row_matches)


def _filter_by_single_value(df: pd.DataFrame, column: str, selected: list[str]) -> pd.Series:
    if not selected or column not in df.columns:
        return pd.Series(True, index=df.index)
    return df[column].astype(str).isin(selected)


def _filter_by_date_range(
    df: pd.DataFrame,
    column: str,
    date_range: tuple | list | None,
) -> pd.Series:
    """Returns a boolean mask for rows falling within [start, end] inclusive."""
    if not isinstance(date_range, (list, tuple)) or len(date_range) != 2 or column not in df.columns:
        return pd.Series(True, index=df.index)

    start_val, end_val = date_range
    if start_val is None and end_val is None:
        return pd.Series(True, index=df.index)

    series = pd.to_datetime(df[column], errors="coerce")
    data_min = series.min()
    data_max = series.max()

    if pd.isna(data_min):
        return pd.Series(True, index=df.index)

    min_ts = pd.Timestamp(start_val) if start_val is not None else data_min
    max_ts = pd.Timestamp(end_val) if end_val is not None else data_max

    if min_ts <= data_min and max_ts >= data_max:
        return pd.Series(True, index=df.index)

    return series.between(min_ts, max_ts, inclusive="both")


def _filter_by_numeric_range(
    df: pd.DataFrame,
    column: str,
    value_range: tuple | list | None,
) -> pd.Series:
    """Returns a boolean mask for numeric values within [low, high]."""
    if not isinstance(value_range, (list, tuple)) or len(value_range) != 2 or column not in df.columns:
        return pd.Series(True, index=df.index)

    series = pd.to_numeric(df[column], errors="coerce")
    data_min, data_max = series.min(), series.max()
    if pd.isna(data_min):
        return pd.Series(True, index=df.index)

    low, high = value_range
    if low <= data_min and high >= data_max:
        return pd.Series(True, index=df.index)

    return series.between(low, high, inclusive="both")


def apply_filters(
    df: pd.DataFrame,
    phases: list[str] | None = None,
    conditions: list[str] | None = None,
    interventions: list[str] | None = None,
    intervention_types: list[str] | None = None,
    collaborators: list[str] | None = None,
    design: list[str] | None = None,
    age: list[str] | None = None,
    sponsors: list[str] | None = None,
    funder_types: list[str] | None = None,
    study_types: list[str] | None = None,
    overall_status: list[str] | None = None,
    sex: list[str] | None = None,
    study_results: list[str] | None = None,
    locations: list[str] | None = None,
    location_text: str = "",
    date_ranges: dict | None = None,
    enrollment_range: tuple | None = None,
    keyword: str = "",
    outcome_keyword: str = "",
    id_keyword: str = "",
    docs_keyword: str = "",
    extra_column: str = "None",
    extra_value: str = "",
) -> pd.DataFrame:
    if df.empty:
        return df

    mask = pd.Series(True, index=df.index)

    # Multi-value delimited columns
    mask &= _filter_by_tokens(df, "Phases", phases, exact_token=True)
    mask &= _filter_by_tokens(df, "Conditions", conditions, exact_token=True)
    mask &= _filter_by_tokens(df, "Interventions", interventions, exact_token=True)
    mask &= _filter_by_intervention_types(df, intervention_types)
    mask &= _filter_by_tokens(df, "Collaborators", collaborators, exact_token=True)
    mask &= _filter_by_tokens(df, "Study Design", design, exact_token=True)
    mask &= _filter_by_tokens(df, "Age", age, delimiter=",", exact_token=True)

    # Location
    mask &= _filter_by_tokens(df, "Locations", locations, exact_token=False)
    if location_text and location_text.strip() and "Locations" in df.columns:
        mask &= (
            df["Locations"]
            .fillna("")
            .astype(str)
            .str.contains(location_text.strip(), case=False, regex=False)
        )

    # Single-value columns
    mask &= _filter_by_single_value(df, "Sponsor", sponsors)
    mask &= _filter_by_single_value(df, "Funder Type", funder_types)
    mask &= _filter_by_single_value(df, "Study Type", study_types)
    mask &= _filter_by_single_value(df, "Study Status", overall_status)
    mask &= _filter_by_single_value(df, "Sex", sex)
    mask &= _filter_by_single_value(df, "Study Results", study_results)

    # Numeric
    mask &= _filter_by_numeric_range(df, "Enrollment", enrollment_range)

    # Dates
    for col, rng in (date_ranges or {}).items():
        mask &= _filter_by_date_range(df, col, rng)

    # Keyword search across key text columns
    if keyword and keyword.strip():
        kw = keyword.strip()
        search_cols = [
            "NCT Number",
            "Study Title",
            "Acronym",
            "Brief Summary",
            "Conditions",
            "Interventions",
            "Sponsor",
        ]
        keyword_mask = pd.Series(False, index=df.index)
        for col in search_cols:
            if col in df.columns:
                keyword_mask |= (
                    df[col].fillna("").astype(str).str.contains(kw, case=False, regex=False)
                )
        mask &= keyword_mask

    # Outcome keyword search across outcome columns
    if outcome_keyword and outcome_keyword.strip():
        okw = outcome_keyword.strip()
        outcome_mask = pd.Series(False, index=df.index)
        for col in ["Primary Outcome Measures", "Secondary Outcome Measures", "Other Outcome Measures"]:
            if col in df.columns:
                outcome_mask |= (
                    df[col].fillna("").astype(str).str.contains(okw, case=False, regex=False)
                )
        mask &= outcome_mask

    # IDs search across NCT Number and Other IDs
    if id_keyword and id_keyword.strip():
        ikw = id_keyword.strip()
        id_mask = pd.Series(False, index=df.index)
        for col in ["NCT Number", "Other IDs"]:
            if col in df.columns:
                id_mask |= (
                    df[col].fillna("").astype(str).str.contains(ikw, case=False, regex=False)
                )
        mask &= id_mask

    # Study documents search
    if docs_keyword and docs_keyword.strip() and "Study Documents" in df.columns:
        mask &= (
            df["Study Documents"]
            .fillna("")
            .astype(str)
            .str.contains(docs_keyword.strip(), case=False, regex=False)
        )

    # Arbitrary column filter
    if (
        extra_column
        and extra_column != "None"
        and extra_column in df.columns
        and extra_value
        and extra_value.strip()
    ):
        mask &= (
            df[extra_column]
            .fillna("")
            .astype(str)
            .str.contains(extra_value.strip(), case=False, regex=False)
        )

    return df[mask]