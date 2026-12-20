from __future__ import annotations

import streamlit as st
from drug_utils import resolve_drug_synonyms
from patent_lookup import match_book_records, search_uspto_odp


def render_patent_panel(
    drug_query: str | None = None,
    sponsor: str = "",
    compact: bool = True,
) -> list[str]:
    """Render inline or standalone Patents & Exclusivity UI and return active synonyms."""
    mode = "inline" if compact else "page"
    trial_syns: dict[str, list[str]] = st.session_state.get("selected_trial_synonyms", {})

    synonyms: list[str] = []
    query = ""

    # 1. Auto-populate from the selected trial row (shared with Market Pulse)
    if trial_syns and not drug_query:
        chosen = st.selectbox(
            "Selected trial intervention",
            options=list(trial_syns.keys()),
            key=f"patent_trial_pick_{mode}",
        )
        query = chosen
        synonyms = trial_syns.get(chosen, [chosen])
    else:
        default_query = (
            drug_query
            or st.session_state.get("selected_intervention")
            or st.session_state.get("active_drug_query", "")
        )
        query = st.text_input(
            "Drug / Biologic / Dev Code",
            value=default_query,
            key=f"patent_query_{mode}",
        )
        if query.strip():
            synonyms = resolve_drug_synonyms(query)

    sponsor_val = st.text_input(
        "Sponsor / Assignee (optional)",
        value=sponsor or st.session_state.get("selected_sponsor", ""),
        key=f"patent_sponsor_{mode}",
    )

    if not query.strip():
        st.caption(
            "Select a trial intervention or enter a drug/biologic name to resolve synonyms and patents."
        )
        return []

    st.session_state["resolved_drug_synonyms"] = synonyms

    # 2. Show resolved synonyms (aliases, dev codes, INN, brand)
    with st.expander(f"Resolved Synonyms ({len(synonyms)})", expanded=not compact):
        st.write(", ".join(synonyms) if synonyms else query)

    # 3. FDA Orange Book / Purple Book local cache match
    book_df = match_book_records(synonyms)
    if not book_df.empty:
        st.dataframe(
            book_df.head(10 if compact else 50),
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.caption(
            "No local Orange/Purple Book cache hit yet (place CSV/Parquet files under `data/patents/`)."
        )

    # 4. Optional USPTO Open Data Portal lookup
    if not compact or st.button("Check USPTO ODP", key="btn_uspto_inline"):
        uspto_df = search_uspto_odp(synonyms, sponsor=sponsor_val)
        if not uspto_df.empty:
            st.dataframe(uspto_df, use_container_width=True, hide_index=True)
        else:
            st.caption("No USPTO ODP results (or `USPTO_ODP_API_KEY` not configured).")

    st.caption("Directional intelligence only — not legal Freedom-to-Operate (FTO) advice.")
    return synonyms


def render_patents_page() -> None:
    st.header("Patents, Exclusivity & Synonym Explorer")
    render_patent_panel(compact=False)
