import re
import pandas as pd

DATE_COLUMNS = [
    "Start Date",
    "Primary Completion Date",
    "Completion Date",
    "First Posted",
    "Results First Posted",
    "Last Update Posted",
]

DEFAULTS = {
    "Study Title": "Untitled",
    "Acronym": "Unknown",
    "Study Status": "Unknown",
    "Conditions": "No conditions",
    "Interventions": "No interventions",
    "Locations": "No locations",
    "Study Type": "Unknown",
    "Phases": "Not Available",
    "Sponsor": "Unknown",
}

# Makes every pipe-separated cell use the same ' | ' separator, whether it came from the API or the CSV
_PIPE = re.compile(r"\s*\|\s*")


def parse_date_column(series: pd.Series) -> pd.Series:
    """Normalizes YYYY-MM and YYYY-MM-DD strings into Pandas Timestamps."""
    cleaned = series.astype(str).str.strip()
    cleaned = cleaned.replace({"": None, "nan": None, "None": None, "Unknown": None, "NaT": None})

    # Append '-01' to partial YYYY-MM dates
    is_year_month = cleaned.str.len() == 7
    cleaned = cleaned.where(~is_year_month, cleaned + "-01")

    return pd.to_datetime(cleaned, format="mixed", errors="coerce")


def normalize_trial_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """Standardizes date columns, delimiters and default text values across API and CSV sources."""
    df = df.copy()

    for col in df.columns:
        if col in DATE_COLUMNS or "date" in col.lower():
            df[col] = parse_date_column(df[col])
        elif df[col].dtype == object or str(df[col].dtype) in ("string", "str"):
            df[col] = df[col].apply(lambda v: _PIPE.sub(" | ", v) if isinstance(v, str) else v)

    for col, fallback in DEFAULTS.items():
        if col not in df.columns:
            df[col] = fallback
        else:
            df[col] = df[col].fillna(fallback)

    return df
