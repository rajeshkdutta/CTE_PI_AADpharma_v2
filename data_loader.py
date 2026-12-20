import pandas as pd
from utils import normalize_trial_dataframe

REQUIRED_COLUMNS = {"NCT Number", "Phases", "Interventions", "Start Date", "Primary Completion Date"}


def load_data(file) -> pd.DataFrame:
    """Loads and validates a clinical trials CSV upload."""
    df = pd.read_csv(file)

    missing = REQUIRED_COLUMNS - set(df.columns)
    if missing:
        raise ValueError(f"Uploaded CSV is missing required columns: {', '.join(sorted(missing))}")

    return normalize_trial_dataframe(df)