import json

import pandas as pd
import streamlit as st
from drug_utils import get_synonyms_for_interventions, split_clean_interventions
from newswire_rss import RSS_FEEDS, _split_clean, fetch_rss_items, match_rss_to_trial
from ui_patent_tab import render_patents_page

st.set_page_config(page_title="Clinical Trial Explorer", layout="wide")

from ui_components import (
    render_landing_page,
    render_sec_intelligence,
    render_sidebar_filters,
    render_user_account,
)

from fetch_data import (
    MAX_STUDIES_DEFAULT,
    build_params,
    fetch_clinical_trials,
    has_search_criteria,
)
from filters import apply_filters
from publication_ui import render_publications
from utils import normalize_trial_dataframe

# if not st.user.is_logged_in and not st.session_state.get("guest_mode", False):
#     render_landing_page("aad_pharma_logo1.jpeg")
#     st.stop()
#
# if st.user.is_logged_in:
#     render_user_account(st.user.email)
# else:
#     st.sidebar.caption("Guest access")
#     if st.sidebar.button("Exit Guest Mode", use_container_width=True):
#         st.session_state["guest_mode"] = False
#         st.rerun()


def home_page():
    st.title("AADpharma")
    st.write("Welcome to the AADpharma!")
    st.write(
        """
        AAD Pharma brings clinical trial records, published papers, 
        and company SEC filings together in one place. Whether you 
        are looking up a specific disease, tracking a drug or intervention, 
        or comparing different sponsors, you can search across active and completed 
        studies to find the exact details you need—without 
        jumping back and forth between multiple websites.
        """
    )
    st.write(
        """
        Once your results load, use the sidebar filters to narrow studies by phase, 
        status, sponsor, funder type, or location. Click any trial row to read its 
        full summary, check linked PubMed literature, and view related regulatory 
        filings right alongside the table. When you are ready, you can export 
        your filtered list as a CSV file for your own analysis or reporting.
        """
    )


def about_page():
    st.title("About Us")
    st.write("Learn more about our simple app.")
    st.write(
        """
        AAD Pharma was created to make clinical trial research faster, 
        clearer, and more practical for everyone who depends on it. 
        Public study records, scientific publications, and company 
        disclosures contain valuable information, but they are often 
        scattered across different websites and buried in hard-to-read formats. 
        We built this platform to cut through that clutter and bring the 
        full picture of a study—from trial design and sponsors to linked 
        literature and regulatory filings—into one clean workspace.
        """
    )
    st.write(
        """
        Our goal is to keep the experience straightforward and useful whether 
        you are comparing drug pipelines, reviewing study outcomes, or simply 
        exploring active trials in a specific disease area. By combining live 
        ClinicalTrials.gov data with flexible filtering and side-by-side context, 
        AAD Pharma helps turn complex medical and regulatory data into clear, 
        actionable insights.
        """
    )


def contact_page():
    st.write("Contact Us @")
    st.write("aadpharma1@gmail.com ")


def render_api_controls() -> dict | None:
    """Renders core API search inputs in a sidebar form."""
    st.sidebar.subheader("Search ClinicalTrials.gov")
    st.sidebar.caption("")

    with st.sidebar.form("api_search_form"):
        cond = st.text_input(
            "Condition",
            placeholder="e.g., hepatocellular carcinoma",
        )
        intr = st.text_input(
            "Intervention / drug",
            placeholder="e.g., pembrolizumab",
        )
        lead = st.text_input(
            "Lead sponsor",
            placeholder="e.g., Genentech",
        )
        term = st.text_input(
            "Keyword",
            placeholder="e.g., fgf21",
        )

        submitted = st.form_submit_button(
            "🔎 Search",
            use_container_width=True,
        )

    progress_area = st.sidebar.empty()

    if not submitted:
        return None

    query = {
        "cond": cond,
        "intr": intr,
        "lead": lead,
        "term": term,
    }
    query = {k: v.strip() for k, v in query.items() if v and v.strip()}
    params = build_params(query=query)

    return {
        "params": params,
        "progress": progress_area,
    }


def render_newswire_panel(selected_trial: dict | None):
    st.subheader("Market Pulse")

    nct_key = str((selected_trial or {}).get("NCT Number") or "none")
    default_query = ""
    if selected_trial:
        interventions = _split_clean(selected_trial.get("Interventions", ""))
        default_query = (
            interventions[0]
            if interventions
            else str(selected_trial.get("Sponsor") or "")
        )

    query_key = f"market_pulse_query_{nct_key}"
    if query_key not in st.session_state:
        st.session_state[query_key] = ""

    col_input, _ = st.columns([4, 1])
    with col_input:
        custom_query = st.text_input(
            "Filter wire by drug, sponsor, or keyword",
            value=st.session_state[query_key],
            placeholder=(
                f"Auto: {default_query}"
                if default_query
                else "e.g., pembrolizumab, Genentech"
            ),
            key=query_key,
        )

    items = fetch_rss_items(tuple(RSS_FEEDS.items()))

    trial_syns = st.session_state.get("selected_trial_synonyms", {})
    syn_terms = [
        s.lower()
        for lst in trial_syns.values()
        for s in lst
        if len(s) >= 3
    ]

    query = custom_query.strip().lower()
    if query:
        matches = [
            item
            for item in items
            if query in f"{item.get('title', '')} {item.get('summary', '')}".lower()
        ]
        status_msg = (
            f"Showing {min(len(matches), 6)} match(es) for '{custom_query.strip()}'."
            if matches
            else f"No RSS matches for '{custom_query.strip()}'. Showing latest biotech headlines:"
        )
        display_items = matches[:6] if matches else items[:6]
    else:
        matches = match_rss_to_trial(items, selected_trial)
        if not matches and syn_terms:
            matches = [
                item
                for item in items
                if any(
                    term in f"{item.get('title', '')} {item.get('summary', '')}".lower()
                    for term in syn_terms[:12]
                )
            ]
        if matches:
            status_msg = (
                f"Showing {min(len(matches), 6)} recent match(es) for this trial."
            )
            display_items = matches[:6]
        else:
            status_msg = (
                "No recent newswire mentions for this trial. "
                "Showing latest biotech headlines:"
            )
            display_items = items[:6]

    st.caption(status_msg)

    for item in display_items:
        with st.container(border=True):
            st.caption(f"{item['source']} · {item['published'] or 'Recent'}")
            title_md = (
                f"**[{item['title']}]({item['link']})**"
                if item["link"]
                else f"**{item['title']}**"
            )
            st.markdown(title_md)
            if item["summary"]:
                st.write(
                    item["summary"][:220]
                    + ("..." if len(item["summary"]) > 220 else "")
                )


def main():
    st.title("Clinical Trial Explorer")

    st.session_state.setdefault("trials_df", pd.DataFrame())
    st.session_state.setdefault("data_label", "")
    st.session_state.setdefault("search_key", "")

    # --- Sidebar: API Search ---
    request = render_api_controls()

    if request is not None:
        params = request["params"]

        if not has_search_criteria(params):
            st.sidebar.warning("Enter at least one search field first.")
        else:
            with st.spinner("Searching Clinical trial records"):
                raw_df = fetch_clinical_trials(
                    params,
                    request["progress"],
                    MAX_STUDIES_DEFAULT,
                )

            if not raw_df.empty:
                summary = ", ".join(
                    f"{k}={v}"
                    for k, v in params.items()
                    if k.startswith(("query.", "filter."))
                )
                st.session_state.trials_df = normalize_trial_dataframe(raw_df)
                st.session_state.data_label = f"API: {summary}"
                st.session_state.search_key = json.dumps(params, sort_keys=True)
                st.session_state.pop("selected_trial", None)
                st.session_state.pop("selected_trial_synonyms", None)
            else:
                st.session_state.trials_df = pd.DataFrame()
                st.session_state.data_label = ""
                st.session_state.search_key = ""
                st.session_state.pop("selected_trial", None)
                st.session_state.pop("selected_trial_synonyms", None)

    df = st.session_state.trials_df

    if not isinstance(df, pd.DataFrame) or df.empty:
        st.info(
            "Use the sidebar to search and download trials from ClinicalTrials.gov."
        )
        return

    st.caption(
        f"Active Dataset: **{st.session_state.data_label}** "
        f"({len(df):,} total studies)"
    )

    # --- Sidebar Filters ---
    filters = render_sidebar_filters(
        df,
        search_key=st.session_state.search_key,
    )
    filtered_df = apply_filters(df, **filters)

    # --- Summary metrics ---
    col1, col2, col3 = st.columns(3)
    col1.metric("Matching Trials", f"{len(filtered_df):,}")
    col2.metric(
        "Unique Sponsors",
        f"{filtered_df['Sponsor'].nunique():,}"
        if "Sponsor" in filtered_df.columns
        else "0",
    )

    phase2_plus = (
        int(
            filtered_df["Phases"]
            .str.contains("PHASE2|PHASE3|PHASE4", case=False, na=False)
            .sum()
        )
        if "Phases" in filtered_df.columns
        else 0
    )
    col3.metric("Phase 2+ Trials", f"{phase2_plus:,}")

    # Main trial workspace and contextual panels
    trial_col, sec_col, pulse_col = st.columns([3, 1, 1], gap="large")

    selected_trial = st.session_state.get("selected_trial")

    with trial_col:
        tab_trials, tab_rankings = st.tabs(
            ["Filtered Trials", "Molecule Rankings"]
        )

        with tab_trials:
            st.subheader("Study-Level Records")

            if filtered_df.empty:
                st.info("No trials match the selected filters.")
            else:
                st.caption(
                    "Select a study for details, publications, patents, and related SEC filings."
                )

                display_df = filtered_df.copy()
                if "NCT Number" in display_df.columns:
                    display_df["Study URL"] = (
                        "https://clinicaltrials.gov/study/"
                        + display_df["NCT Number"].astype(str)
                    )

                for col in display_df.columns:
                    if (
                        "date" in col.lower()
                        and pd.api.types.is_datetime64_any_dtype(display_df[col])
                    ):
                        display_df[col] = display_df[col].dt.strftime("%Y-%m-%d")

                col_config = {}
                if "Study URL" in display_df.columns:
                    col_config["Study URL"] = st.column_config.LinkColumn(
                        "Study URL",
                        display_text="View Details",
                    )

                selection = st.dataframe(
                    display_df,
                    use_container_width=True,
                    hide_index=True,
                    on_select="rerun",
                    selection_mode="single-row",
                    column_config=col_config,
                )

                selected_rows = selection.selection.rows
                if selected_rows:
                    row_idx = selected_rows[0]
                    selected_trial = display_df.iloc[row_idx].to_dict()
                    st.session_state["selected_trial"] = selected_trial

                    cleaned_interventions = split_clean_interventions(
                        selected_trial.get("Interventions", "")
                    )
                    trial_syns = get_synonyms_for_interventions(cleaned_interventions)
                    st.session_state["selected_trial_synonyms"] = trial_syns
                    st.session_state["selected_intervention"] = (
                        cleaned_interventions[0] if cleaned_interventions else ""
                    )
                    st.session_state["selected_sponsor"] = str(
                        selected_trial.get("Sponsor", "") or ""
                    )
                    st.session_state["resolved_drug_synonyms"] = list(
                        dict.fromkeys(
                            s for lst in trial_syns.values() for s in lst
                        )
                    )

                    with st.container(border=True):
                        st.markdown(
                            f"### {selected_trial.get('NCT Number', '')} — "
                            f"{selected_trial.get('Study Title', 'Untitled')}"
                        )

                        available_cols = [
                            c for c in display_df.columns if c != "Study URL"
                        ]
                        default_idx = (
                            available_cols.index("Brief Summary")
                            if "Brief Summary" in available_cols
                            else 0
                        )
                        chosen_col = st.selectbox(
                            "Select column to read full cell text",
                            options=available_cols,
                            index=default_idx,
                            key=f"cell_reader_col_{selected_trial.get('NCT Number', row_idx)}",
                        )
                        cell_val = selected_trial.get(chosen_col, "")
                        st.write("" if pd.isna(cell_val) else str(cell_val))

                        st.divider()
                        nct_number = selected_trial.get("NCT Number", "")
                        if pd.notna(nct_number) and nct_number:
                            render_publications(str(nct_number))

        with tab_rankings:
            st.subheader("Molecule Rankings")
            st.caption(
                "Molecule ranking view is available through the existing ranking workflow."
            )

        trials_csv = filtered_df.to_csv(index=False).encode("utf-8")
        st.download_button(
            "Download Filtered Trials (CSV)",
            data=trials_csv,
            file_name="filtered_clinical_trials.csv",
            mime="text/csv",
        )

    with sec_col:
        render_sec_intelligence(selected_trial)

    with pulse_col:
        render_newswire_panel(selected_trial)


def explorer_page():
    main()


pages = [
    st.Page(explorer_page, title="Home", icon=":material/home:", default=True),
    st.Page(render_patents_page, title="Patents", icon=":material/gavel:"),
    st.Page(about_page, title="About", icon=":material/info:"),
    st.Page(contact_page, title="Contact", icon=":material/mail:"),
]

current_page = st.navigation(pages, position="top")
current_page.run()
