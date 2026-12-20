import streamlit as st

from pubmed_linker import search_trial_publications


@st.cache_data(ttl=86400, show_spinner=False)
def get_publications(nct_number):
    return search_trial_publications(nct_number, max_results=5)


def render_publications(nct_number):

    st.markdown("### Related Publications")

    if st.button(
        "Find Publications",
        key=f"find_publications_{nct_number}",
        use_container_width=True,
    ):
        st.session_state[f"show_publications_{nct_number}"] = True

    if not st.session_state.get(f"show_publications_{nct_number}", False):
        return

    with st.spinner("Searching PubMed..."):
        publications = get_publications(nct_number)

    if not publications:
        st.info("No publications explicitly linked to this NCT number were found.")
        return

    st.caption(
        f"Showing {len(publications)} most recent publications "
        f"linked to {nct_number}."
    )

    for i, paper in enumerate(publications, start=1):

        with st.expander(f"{i}. {paper['Title']}", expanded=(i == 1)):

            st.caption(
                f"{paper['Authors']} | {paper['Year']} | PMID: {paper['PMID']}"
            )

            if paper["Abstract"]:
                st.markdown("**Abstract**")
                st.markdown(paper["Abstract"])
            else:
                st.info("Abstract not available in PubMed.")

            if paper["DOI"]:
                st.markdown(
                    f"[Open DOI](https://doi.org/{paper['DOI']})"
                )

            st.markdown(
                f"[Open full PubMed record]({paper['PubMed_URL']})"
            )