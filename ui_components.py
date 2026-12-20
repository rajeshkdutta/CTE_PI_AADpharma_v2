from collections import Counter
import pandas as pd
import streamlit as st

def render_landing_page(logo_path: str = "aad_pharma_logo1.jpeg"):
    st.markdown(
        """
        <style>
        div[data-testid="stImage"] img {
        margin: 0 auto;
        display: block;
        }
        .landing-title {
            text-align: center;
            font-size: 4rem;
            font-weight: 500;
            color: #111827;
            margin-top: 0.5rem;
            margin-bottom: 1.2rem;
            line-height: 1.2;
        }
        .landing-subtitle {
            text-align: center;
            font-size: 1.5rem;
            font-weight: 400;
            max-width: 1000px;
            color: #374151;
            margin: 0 auto 1.6rem auto;
            line-height: 1.45;
        }
        .landing-redirect {
            text-align: center;
            font-size: 1.5rem;
            color: #0f766e;
            margin: 0 auto 2.8rem auto;
        }
        .landing-prompt {
            text-align: center;
            font-size: 0.98rem;
            font-weight: 500;
            color: #6b7280;
            margin-bottom: 0.75rem;
        }
        div[data-testid="stButton"] button[kind="primary"] {
            background-color: #c23b45;
            border-color: #c23b45;
            color: #ffffff;
            border-radius: 6px;
            padding: 0.55rem 1rem;
            font-weight: 500;
        }
        div[data-testid="stButton"] button[kind="primary"]:hover {
            background-color: #a8323b;
            border-color: #a8323b;
        }
        div[data-testid="stButton"] button[kind="secondary"] {
            background-color: #ffffff;
            border: 1px solid #d9d9d9;
            color: #333333;
            border-radius: 6px;
            padding: 0.55rem 1rem;
            font-weight: 500;
        }
        .landing-footer {
            position: fixed;
            right: 24px;
            bottom:45px;
            text-align: right;
            font-size: 0.85rem;
            color: #6b7280;
            line-height: 1.4;
            z-index: 100;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    _, logo_col, _ = st.columns([1.8, 1.4, 1.4])
    with logo_col:
        st.image(logo_path, width=300)

    st.markdown(
        '<div class="landing-title">Navigate Clinical Trial Data with Precision</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        """
        <div class="landing-subtitle">
            Whether you're evaluating drug efficacy, benchmarking clinical pipelines,
            analyzing safety profiles, or tracking trial outcomes, our structured search
            paths get you to the exact data you need—fast.
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="landing-redirect">Not an analyst? Explore active trials and treatment options for patients.</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="landing-prompt">Choose how you want to access AADPharma.</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        """
        <div class="landing-footer">
        Data sourced from ClinicalTrials.gov<br>
        &copy; AADpharma &bull; All rights reserved
        </div>
        """,
        unsafe_allow_html=True,
    )

    _, btn_col1, btn_col2, _ = st.columns([2, 1, 1, 2], gap="medium")
    with btn_col1:
        st.button(
            "Continue with Google",
            on_click=st.login,
            type="primary",
            width=300,
        )

    with btn_col2:
        if st.button("Continue as Guest", type="secondary", width=300):
            st.session_state["guest_mode"] = True
            st.rerun()


from filters import apply_filters

# Multi-value columns: (label, state key, apply param, column, delimiter)
MULTI_FILTERS = [
    ("Phase(s)", "filter_phases", "phases", "Phases", "|"),
    ("Condition(s) / indication", "filter_conditions", "conditions", "Conditions", "|"),
    ("Intervention(s) / molecule", "filter_interventions", "interventions", "Interventions", "|"),
    ("Collaborator(s)", "filter_collaborators", "collaborators", "Collaborators", "|"),
    ("Study design", "filter_design", "design", "Study Design", "|"),
    ("Age group", "filter_age", "age", "Age", ","),
]

# Single-value columns: (label, state key, apply param, column)
SINGLE_FILTERS = [
    ("Sponsor(s)", "filter_sponsors", "sponsors", "Sponsor"),
    ("Funder type", "filter_funder_types", "funder_types", "Funder Type"),
    ("Study type(s)", "filter_study_types", "study_types", "Study Type"),
    ("Study status(es)", "filter_overall_status", "overall_status", "Study Status"),
    ("Sex", "filter_sex", "sex", "Sex"),
    ("Has posted results", "filter_study_results", "study_results", "Study Results"),
]

# Date columns: (label, column)
DATE_COLUMNS = [
    ("Start date", "Start Date"),
    ("Primary completion date", "Primary Completion Date"),
    ("Completion date", "Completion Date"),
    ("First posted", "First Posted"),
    ("Results first posted", "Results First Posted"),
    ("Last update posted", "Last Update Posted"),
]

INTERVENTION_TYPE_KEY = "filter_intervention_types"
COUNTRY_KEY = "filter_countries"
CITY_KEY = "filter_city"
OUTCOME_KEY = "filter_outcome_keyword"
ID_KEY = "filter_id_keyword"
DOCS_KEY = "filter_docs_keyword"
EXTRA_COL_KEY = "filter_extra_col"
EXTRA_VAL_KEY = "filter_extra_val"

STATE_TO_PARAM = {key: param for _, key, param, _, _ in MULTI_FILTERS} | {
    key: param for _, key, param, _ in SINGLE_FILTERS
}

def render_user_account(user_email):
    import streamlit as st

    st.sidebar.divider()
    st.sidebar.caption("AADPharma Account")
    st.sidebar.write(user_email)

    if st.sidebar.button("Sign out", key="aadpharma_logout"):
        st.logout()
def _date_key(col):
    return f"filter_date::{col}"


def _count_tokens(series: pd.Series, delimiter: str = "|") -> Counter:
    """Counts occurrences of each delimited token across rows."""
    counts = Counter()
    for entry in series.dropna().astype(str):
        tokens = {item.strip() for item in entry.split(delimiter) if item.strip()}
        counts.update(tokens)
    return counts


def _count_intervention_types(series: pd.Series, delimiter: str = "|") -> Counter:
    """Counts trials containing each intervention prefix (e.g., DRUG, BIOLOGIC)."""
    counts = Counter()
    for entry in series.dropna().astype(str):
        row_types = set()
        for item in entry.split(delimiter):
            item = item.strip()
            if ":" in item:
                itype = item.split(":", 1)[0].strip().upper()
                if itype:
                    row_types.add(itype)
        counts.update(row_types)
    return counts


def _count_countries(series: pd.Series, delimiter: str = " | ") -> Counter:
    """Extracts and counts unique Country names from location strings."""
    counts = Counter()
    for entry in series.dropna():
        row_countries = set()
        for loc in str(entry).split(delimiter):
            loc = loc.strip()
            if not loc or loc == "No locations":
                continue
            if "Korea, Republic of" in loc:
                country = "Korea, Republic of"
            elif "," in loc:
                country = loc.rsplit(",", 1)[-1].strip()
            else:
                country = loc
            if country and country != "No Country":
                row_countries.add(country)
        counts.update(row_countries)
    return counts


def _count_values(series: pd.Series) -> Counter:
    """Counts occurrences of single-value columns."""
    return Counter(series.dropna().astype(str).tolist())


def _clamp_date_range(current_val, min_date, max_date):
    """Ensures stored date range tuple stays strictly within [min_date, max_date]."""
    if not current_val or not isinstance(current_val, (tuple, list)):
        return (min_date, max_date)
    if len(current_val) == 1:
        (single_val,) = current_val
        d0 = max(min_date, min(max_date, single_val))
        return (d0,)
    first_val, second_val, *_ = current_val
    d0 = max(min_date, min(max_date, first_val))
    d1 = max(min_date, min(max_date, second_val))
    if d0 > d1:
        d0, d1 = min_date, max_date
    return (d0, d1)


def _to_dates(series: pd.Series) -> pd.Series:
    """Converts date strings (including YYYY-MM) to datetimes."""
    return pd.to_datetime(series, errors="coerce")


def _build_defaults(df: pd.DataFrame):
    """Default filter values and the data bounds for dates."""
    defaults = {}
    for _, key, *_ in MULTI_FILTERS:
        defaults[key] = []
    for _, key, *_ in SINGLE_FILTERS:
        defaults[key] = []
    defaults[INTERVENTION_TYPE_KEY] = []
    defaults[COUNTRY_KEY] = []
    defaults[CITY_KEY] = ""
    defaults[OUTCOME_KEY] = ""
    defaults[ID_KEY] = ""
    defaults[DOCS_KEY] = ""
    defaults[EXTRA_COL_KEY] = "None"
    defaults[EXTRA_VAL_KEY] = ""

    bounds = {}
    for _, col in DATE_COLUMNS:
        if col in df.columns and df[col].notna().any():
            bound = (df[col].min().date(), df[col].max().date())
        else:
            bound = None
        bounds[col] = bound
        defaults[_date_key(col)] = bound

    return defaults, bounds


def _selections(exclude: str | None = None) -> dict:
    """Current filter values as apply_filters() arguments."""
    s = st.session_state
    sel = {}
    for key, param in STATE_TO_PARAM.items():
        sel[param] = [] if key == exclude else list(s.get(key, []))

    sel["intervention_types"] = (
        [] if exclude == INTERVENTION_TYPE_KEY else list(s.get(INTERVENTION_TYPE_KEY, []))
    )
    sel["locations"] = [] if exclude == COUNTRY_KEY else list(s.get(COUNTRY_KEY, []))
    sel["location_text"] = "" if exclude == CITY_KEY else (s.get(CITY_KEY) or "").strip()

    sel["outcome_keyword"] = "" if exclude == OUTCOME_KEY else s.get(OUTCOME_KEY, "")
    sel["id_keyword"] = "" if exclude == ID_KEY else s.get(ID_KEY, "")
    sel["docs_keyword"] = "" if exclude == DOCS_KEY else s.get(DOCS_KEY, "")
    sel["extra_column"] = s.get(EXTRA_COL_KEY, "None")
    sel["extra_value"] = s.get(EXTRA_VAL_KEY, "")
    sel["date_ranges"] = {
        col: None if exclude == _date_key(col) else s.get(_date_key(col))
        for _, col in DATE_COLUMNS
    }
    return sel


def _subset(df: pd.DataFrame, exclude: str | None = None) -> pd.DataFrame:
    return apply_filters(df, **_selections(exclude))


def _pick(label: str, key: str, counts: Counter):
    """Multiselect whose options are dynamically filtered values with counts."""
    current = st.session_state.get(key, [])
    options = sorted(set(counts.keys()) | set(current))
    return st.sidebar.multiselect(
        label,
        options=options,
        key=key,
    )


def _render_single(df, label, key, col):
    counts = _count_values(_subset(df, exclude=key)[col]) if col in df.columns else Counter()
    return _pick(label, key, counts)


def _render_multi(df, label, key, col, delimiter):
    counts = _count_tokens(_subset(df, exclude=key)[col], delimiter) if col in df.columns else Counter()
    return _pick(label, key, counts)


def render_sidebar_filters(df: pd.DataFrame, search_key: str = "") -> dict:
    """Renders refine filters for loaded trials and returns active filter arguments."""
    if not isinstance(df, pd.DataFrame) or df.empty:
        return {}

    st.sidebar.header("Refine results")
    st.sidebar.caption("Narrows the trials")

    df = df.copy()
    for col in [c for _, c in DATE_COLUMNS]:
        if col in df.columns:
            df[col] = _to_dates(df[col])

    defaults, bounds = _build_defaults(df)

    dataset_sig = (
        search_key,
        len(df),
        tuple(df["NCT Number"].head(5).tolist()) if "NCT Number" in df.columns else (),
    )
    if st.session_state.get("_active_dataset_sig") != dataset_sig:
        st.session_state["_active_dataset_sig"] = dataset_sig
        for key, default_val in defaults.items():
            st.session_state[key] = default_val

    for key, default_val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = default_val

    for _, col in DATE_COLUMNS:
        if bounds[col] is not None:
            st.session_state[_date_key(col)] = _clamp_date_range(
                st.session_state[_date_key(col)], *bounds[col]
            )

    if st.sidebar.button("Reset all filters", use_container_width=True):
        for key, default_val in defaults.items():
            st.session_state[key] = default_val
        st.rerun()

    
    _render_single(df, SINGLE_FILTERS[1][0], SINGLE_FILTERS[1][1], SINGLE_FILTERS[1][3])
    _render_single(df, SINGLE_FILTERS[0][0], SINGLE_FILTERS[0][1], SINGLE_FILTERS[0][3])
    
    _render_multi(df, MULTI_FILTERS[3][0], MULTI_FILTERS[3][1], MULTI_FILTERS[3][3], MULTI_FILTERS[3][4])

    
    for label, key, _, col, delim in MULTI_FILTERS[:3]:
        _render_multi(df, label, key, col, delim)
    if "Interventions" in df.columns:
        itype_counts = _count_intervention_types(
            _subset(df, exclude=INTERVENTION_TYPE_KEY)["Interventions"]
        )
        _pick("Intervention type", INTERVENTION_TYPE_KEY, itype_counts)
    _render_single(df, SINGLE_FILTERS[2][0], SINGLE_FILTERS[2][1], SINGLE_FILTERS[2][3])
    _render_multi(df, MULTI_FILTERS[4][0], MULTI_FILTERS[4][1], MULTI_FILTERS[4][3], MULTI_FILTERS[4][4])

    
    _render_single(df, SINGLE_FILTERS[3][0], SINGLE_FILTERS[3][1], SINGLE_FILTERS[3][3])
    _render_single(df, SINGLE_FILTERS[4][0], SINGLE_FILTERS[4][1], SINGLE_FILTERS[4][3])
    _render_single(df, SINGLE_FILTERS[5][0], SINGLE_FILTERS[5][1], SINGLE_FILTERS[5][3])
    _render_multi(df, MULTI_FILTERS[5][0], MULTI_FILTERS[5][1], MULTI_FILTERS[5][3], MULTI_FILTERS[5][4])

   
    country_counts = (
        _count_countries(_subset(df, exclude=COUNTRY_KEY)["Locations"])
        if "Locations" in df.columns
        else Counter()
    )
    _pick("Country", COUNTRY_KEY, country_counts)
    st.sidebar.text_input(
        "Facility or city contains",
        placeholder="e.g., Boston, MD Anderson",
        key=CITY_KEY,
    )

    # Dates
    with st.sidebar.expander("Dates"):
        for label, col in DATE_COLUMNS:
            if bounds[col] is None:
                continue
            min_d, max_d = bounds[col]
            st.date_input(label, min_value=min_d, max_value=max_d, key=_date_key(col))

    

    return _selections()


def render_sec_intelligence(selected_trial=None):
    """Render user-triggered SEC EDGAR search and Patents tab in the right panel."""
    import os
    from sec_data import fetch_8k_exhibit_99_1
    from ui_patent_tab import render_patent_panel

    st.subheader("Pharma Intelligence")

    trial = selected_trial or {}
    nct = str(trial.get("NCT Number", "") or "")
    sponsor = str(trial.get("Sponsor", "") or "")
    interventions = str(trial.get("Interventions", "") or "")

    sec_tab, patent_tab = st.tabs(["SEC 8-K", "Patents & Synonyms"])

    with sec_tab:
        st.caption("Search SEC filings")

        # Suggest sponsor name first, with intervention as fallback.
        suggested = ""

        if sponsor and sponsor.lower() not in {"nan", "none"}:
            suggested = sponsor.strip()
        elif interventions and interventions.lower() not in {"nan", "none"}:
            suggested = interventions.split("|")[0].strip()
            if ":" in suggested:
                suggested = suggested.split(":", 1)[-1].strip()

        form_key = f"sec_search_form_{nct or 'general'}"
        input_key = f"sec_search_term_{nct or 'general'}"
        if input_key not in st.session_state:
            st.session_state[input_key] = suggested

        if nct:
            st.caption(f"Selected trial: {nct}")

        with st.form(form_key):
            search_term = st.text_input(
                "Search term",
                key=input_key,
                placeholder="Enter a drug, company, or NCT number",
                help="This search is submitted to SEC EDGAR only when you click the button.",
            )
            submitted = st.form_submit_button(
                "Search SEC Filings",
                use_container_width=True,
            )

        if submitted:
            if not search_term.strip():
                st.warning("Enter a company, drug, or NCT number.")
            else:
                user_agent = os.environ.get(
                    "AADPHARMA_SEC_USER_AGENT",
                    "AADpharma/1.0 contact:rajeshkumardutta@gmail.com",
                )
                with st.spinner("Searching SEC EDGAR..."):
                    try:
                        results = fetch_8k_exhibit_99_1(
                            search_term=search_term.strip(),
                            user_agent=user_agent,
                            max_results=5,
                        )
                        st.session_state["sec_search_results"] = results
                        st.session_state["sec_search_label"] = search_term.strip()
                        st.session_state.pop("sec_search_error", None)
                    except Exception as exc:
                        st.session_state["sec_search_results"] = []
                        st.session_state["sec_search_error"] = str(exc)

        error = st.session_state.get("sec_search_error")
        if error:
            st.error(f"SEC search failed: {error}")

        results = st.session_state.get("sec_search_results", [])
        previous_term = st.session_state.get("sec_search_label")
        if previous_term and not error:
            st.caption(f"Results for: **{previous_term}**")

        if previous_term and not results and not error:
            st.info("No matching Exhibit 99 HTML documents were found.")

        for index, item in enumerate(results):
            with st.container(border=True):
                st.markdown(
                    f"**{item.get('entity_name', 'Unknown company')}**"
                )
                st.caption(
                    f"{item.get('file_date', 'Date unavailable')} · "
                    f"{item.get('form', 'SEC filing')}"
                )
                preview = (item.get("text") or "").strip()
                if preview:
                    st.write(preview[:650] + ("…" if len(preview) > 650 else ""))
                st.markdown(f"[Open original SEC filing]({item.get('url', '')})")

        st.caption("Source: SEC public filings. AADpharma is not affiliated with the SEC.")

    with patent_tab:
        render_patent_panel(
            drug_query=None,  # auto-reads st.session_state["selected_trial_synonyms"]
            sponsor=sponsor if sponsor.lower() not in {"nan", "none"} else "",
            compact=True,
        )

    st.caption("Source: SEC public filings. AADpharma is not affiliated with the SEC.")
