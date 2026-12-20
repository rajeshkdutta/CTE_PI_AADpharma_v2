import numpy as np
import pandas as pd
import streamlit as st

EXCLUDED_INTERVENTIONS = {
    "no interventions",
    "placebo",
    "standard of care",
    "sham",
    "control",
    "no intervention",
    "unnamed",
}


def _single_condition_gaps(cond_group: pd.DataFrame) -> tuple[float | None, float | None]:
    """Computes P1->P2 and P2->P3 day gaps within a single (Intervention, Condition) pair."""
    phases = cond_group["Phases"].fillna("")

    has_p1 = phases.str.contains("PHASE1", case=False, regex=False)
    has_p2 = phases.str.contains("PHASE2", case=False, regex=False)
    has_p3 = phases.str.contains("PHASE3", case=False, regex=False)

    # Exclude combined PHASE1|PHASE2 from P1 end when standalone PHASE2 exists
    p1_only = cond_group[has_p1 & ~has_p2]
    p1_source = p1_only if not p1_only.empty else cond_group[has_p1]
    p1_end = p1_source["Primary Completion Date"].min()

    # For P2->P3: use standalone PHASE2 for P2 end, and standalone PHASE3 for P3 start
    p2_only = cond_group[has_p2 & ~has_p3]
    p3_only = cond_group[has_p3 & ~has_p2]

    # P2 start (for P1->P2 gap) can include PHASE1|PHASE2 or PHASE2
    p2_for_p1_gap = cond_group[has_p2 & ~has_p1]
    if p2_for_p1_gap.empty:
        p2_for_p1_gap = cond_group[has_p2]
    p2_start = p2_for_p1_gap["Start Date"].min()

    p2_end = p2_only["Primary Completion Date"].min()
    p3_start = p3_only["Start Date"].min()

    gap_p1_p2 = float((p2_start - p1_end).days) if pd.notnull(p1_end) and pd.notnull(p2_start) else None
    gap_p2_p3 = float((p3_start - p2_end).days) if pd.notnull(p2_end) and pd.notnull(p3_start) else None

    return gap_p1_p2, gap_p2_p3


def compute_phase_gaps(intervention_group: pd.DataFrame) -> dict:
    """Aggregates condition-specific phase transition gaps for a single molecule."""
    p1_p2_gaps = []
    p2_p3_gaps = []

    # Explode conditions so multi-condition studies match across shared indications
    cond_exploded = (
        intervention_group.assign(
            _Condition=intervention_group["Conditions"].fillna("Unknown").str.split(" | ", regex=False)
        )
        .explode("_Condition")
    )
    cond_exploded["_Condition"] = cond_exploded["_Condition"].str.strip()

    for _, cond_df in cond_exploded.groupby("_Condition"):
        # Deduplicate NCT Numbers within the condition subgroup
        cond_df = cond_df.drop_duplicates(subset=["NCT Number"])
        g12, g23 = _single_condition_gaps(cond_df)
        if g12 is not None:
            p1_p2_gaps.append(g12)
        if g23 is not None:
            p2_p3_gaps.append(g23)

    median_p1_p2 = round(float(np.median(p1_p2_gaps)), 1) if p1_p2_gaps else None
    median_p2_p3 = round(float(np.median(p2_p3_gaps)), 1) if p2_p3_gaps else None

    return {
        "Median ΔP1→P2 (days)": median_p1_p2,
        "Median ΔP2→P3 (days)": median_p2_p3,
    }


def compute_molecule_rankings(df: pd.DataFrame) -> pd.DataFrame:
    """Builds a ranked DataFrame of interventions/molecules from filtered trials."""
    if df.empty:
        return pd.DataFrame()

    filtered = df.dropna(subset=["Interventions", "Phases"]).copy()
    exploded = (
        filtered.assign(Intervention=filtered["Interventions"].str.split(" | ", regex=False))
        .explode("Intervention")
    )
    exploded["Intervention"] = exploded["Intervention"].str.strip()

    exploded = exploded[
        (exploded["Intervention"] != "")
        & (~exploded["Intervention"].str.lower().isin(EXCLUDED_INTERVENTIONS))
    ]

    if exploded.empty:
        return pd.DataFrame()

    # Deduplicate (Intervention, NCT Number) in case an intervention appeared twice in one trial
    exploded = exploded.drop_duplicates(subset=["Intervention", "NCT Number"])

    base_ranking = exploded.groupby("Intervention", as_index=False).agg(
        Total_Trials=("NCT Number", "nunique"),
        Phase2_or_higher=(
            "Phases",
            lambda x: int(x.str.contains("PHASE2|PHASE3|PHASE4", case=False, na=False).sum()),
        ),
        Unique_Sponsors=("Sponsor", "nunique"),
        Most_Recent_Trial=("Start Date", "max"),
    )

    gap_rows = []
    for intervention, group in exploded.groupby("Intervention"):
        gaps = compute_phase_gaps(group)
        gaps["Intervention"] = intervention
        gap_rows.append(gaps)

    phase_gaps = pd.DataFrame(gap_rows)

    ranking = base_ranking.merge(phase_gaps, on="Intervention", how="left")
    ranking = ranking.sort_values(
        by=["Phase2_or_higher", "Total_Trials", "Most_Recent_Trial"],
        ascending=[False, False, False],
    ).reset_index(drop=True)

    ranking["Most_Recent_Trial"] = pd.to_datetime(ranking["Most_Recent_Trial"]).dt.strftime("%Y-%m-%d")

    return ranking


def rank_interventions(df: pd.DataFrame) -> pd.DataFrame:
    """Renders the Molecule Ranking Dashboard and returns the ranked DataFrame."""
    st.subheader("Molecule Ranking Dashboard")

    ranking = compute_molecule_rankings(df)

    if ranking.empty:
        st.info("No qualifying drug or intervention records match the current filters.")
        return ranking

    st.dataframe(
        ranking,
        use_container_width=True,
        hide_index=True,
        column_config={
            "Median ΔP1→P2 (days)": st.column_config.NumberColumn(
                "Median ΔP1→P2 (days)",
                help="Median days from earliest standalone Phase 1 primary completion to earliest Phase 2 start within the same condition.",
                format="%.0f",
            ),
            "Median ΔP2→P3 (days)": st.column_config.NumberColumn(
                "Median ΔP2→P3 (days)",
                help="Median days from earliest standalone Phase 2 primary completion to earliest standalone Phase 3 start within the same condition.",
                format="%.0f",
            ),
        },
    )

    csv = ranking.to_csv(index=False).encode("utf-8")
    st.download_button(
        "Download Molecule Rankings (CSV)",
        data=csv,
        file_name="molecule_rankings.csv",
        mime="text/csv",
    )

    return ranking
