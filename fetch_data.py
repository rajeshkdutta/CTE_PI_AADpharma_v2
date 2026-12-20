import json
import urllib.parse
import urllib.request
import pandas as pd
import streamlit as st

MAX_STUDIES_DEFAULT = 5000

# Same 30 columns, as the ClinicalTrials.gov CSV download
CSV_COLUMNS = [
    "NCT Number", "Conditions", "Interventions", "Study Title", "Study URL", "Acronym", "Study Status", "Brief Summary",
    "Study Results",  "Primary Outcome Measures",
    "Secondary Outcome Measures", "Other Outcome Measures", "Sponsor", "Collaborators",
    "Sex", "Age", "Phases", "Enrollment", "Funder Type", "Study Type", "Study Design",
    "Results First Posted", "Last Update Posted", "Locations", "Study Documents",
]

# Map friendly keys -> API parameter names
QUERY_FIELDS = {
    "cond": "query.cond",
    "term": "query.term",
    "titles": "query.titles",
    "intr": "query.intr",
    "outc": "query.outc",
    "spons": "query.spons",
    "lead": "query.lead",
    "id": "query.id",
    "patient": "query.patient",
    "locn": "query.locn",
    "town": "query.town",
    "state": "query.state",
    "country": "query.country",
}

FILTER_FIELDS = {
    "overall_status": "filter.overallStatus",
    "geo": "filter.geo",
    "ids": "filter.ids",
    "advanced": "filter.advanced",
}

# Separator for multi-value cells (matches the CSV format after normalization)
DELIM = " | "


def build_params(query: dict | None = None,
                 filters: dict | None = None,
                 sort: str | None = None,
                 fields: str | None = None) -> dict:
    """Builds API params from only the non-empty values."""
    params = {"format": "json", "pageSize": 1000, "countTotal": "true"}

    for key, value in (query or {}).items():
        if value and key in QUERY_FIELDS:
            params[QUERY_FIELDS[key]] = value

    for key, value in (filters or {}).items():
        if value and key in FILTER_FIELDS:
            params[FILTER_FIELDS[key]] = value

    if sort:
        params["sort"] = sort
    if fields:
        params["fields"] = fields

    return params


def has_search_criteria(params: dict) -> bool:
    """True if at least one query.* or filter.* parameter is set."""
    return any(k.startswith(("query.", "filter.")) for k in params)


@st.cache_data(ttl=3600, show_spinner=False)
def _fetch_studies_api(params: dict, max_studies: int = MAX_STUDIES_DEFAULT) -> list[dict]:
    """Fetches study records from the ClinicalTrials.gov v2 API, up to max_studies."""
    base_url = "https://clinicaltrials.gov/api/v2/studies"
    params = dict(params)  # don't mutate the cached argument
    all_studies = []

    while True:
        url = f"{base_url}?{urllib.parse.urlencode(params)}"
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "curl/8.5.0", "Accept": "application/json"},
            method="GET",
        )

        with urllib.request.urlopen(req, timeout=30) as resp:
            status = resp.status
            content_type = resp.headers.get("Content-Type", "")
            raw_text = resp.read().decode("utf-8", errors="replace").strip()

        if not raw_text:
            raise RuntimeError(f"Empty response (HTTP {status}) from {url}")

        if "text/html" in content_type.lower() or raw_text.startswith(("<!DOCTYPE", "<html")):
            raise RuntimeError(
                f"ClinicalTrials.gov returned HTML instead of JSON (HTTP {status}, URL: {url}). "
                "Your network/proxy or IP may be intercepted by a captive portal or CDN."
            )

        data = json.loads(raw_text)
        studies = data.get("studies", [])
        if not studies:
            break

        all_studies.extend(studies)
        if len(all_studies) >= max_studies:
            return all_studies[:max_studies]

        next_page_token = data.get("nextPageToken")
        if next_page_token:
            params["pageToken"] = next_page_token
        else:
            break

    return all_studies


def _join(items, sep=DELIM):
    """Join non-empty values with the given separator."""
    return sep.join(str(i) for i in items if i not in (None, ""))


def _outcomes(items):
    """Format outcome measures as 'measure, description, time frame', joined by ' | '."""
    rows = []
    for o in items or []:
        text = ", ".join(p for p in [o.get("measure", ""), o.get("description", ""), o.get("timeFrame", "")] if p)
        if text:
            rows.append(text)
    return _join(rows)


def study_to_row(study: dict) -> dict:
    """Converts one ClinicalTrials.gov v2 study record into the 30 CSV columns."""
    p = study.get("protocolSection", {})
    ident = p.get("identificationModule", {})
    status = p.get("statusModule", {})
    desc = p.get("descriptionModule", {})
    cond = p.get("conditionsModule", {})
    design = p.get("designModule", {})
    arms = p.get("armsInterventionsModule", {})
    outcomes = p.get("outcomesModule", {})
    sponsor_mod = p.get("sponsorCollaboratorsModule", {})
    elig = p.get("eligibilityModule", {})
    loc_mod = p.get("contactsLocationsModule", {})
    lead = sponsor_mod.get("leadSponsor", {})

    nct = ident.get("nctId")

    interventions = _join(
    f"{i.get('type', '')}: {i.get('name', '')}"
    if i.get("type") and i.get("name")
    else i.get("name") or i.get("type")
    for i in arms.get("interventions", [])
    if isinstance(i, dict)
)

    locations = []
    for loc in loc_mod.get("locations", []):
        text = ", ".join(x for x in [loc.get("facility"), loc.get("city"), loc.get("state"),
                                     loc.get("zip"), loc.get("country")] if x)
        if text:
            locations.append(text)

    design_info = design.get("designInfo", {})
    design_parts = [
        f"Allocation: {design_info['allocation']}" if design_info.get("allocation") else None,
        f"Intervention Model: {design_info['interventionModel']}" if design_info.get("interventionModel") else None,
        f"Masking: {design_info.get('maskingInfo', {}).get('masking')}"
        if design_info.get("maskingInfo", {}).get("masking") else None,
        f"Primary Purpose: {design_info['primaryPurpose']}" if design_info.get("primaryPurpose") else None,
    ]

    other_ids = [ident.get("orgStudyIdInfo", {}).get("id")] + [
        s.get("id") for s in ident.get("secondaryIdInfos", [])
    ]

    documents = []
    for doc in study.get("documentSection", {}).get("largeDocumentModule", {}).get("largeDocs", []):
        text = ", ".join(x for x in [doc.get("label"), doc.get("url")] if x)
        if text:
            documents.append(text)

    return {
        "NCT Number": nct,
        "Study Title": ident.get("briefTitle"),
        "Study URL": f"https://clinicaltrials.gov/study/{nct}" if nct else None,
        "Acronym": ident.get("acronym"),
        "Study Status": status.get("overallStatus"),
        "Brief Summary": desc.get("briefSummary"),
        "Study Results": "YES" if study.get("hasResults") else "NO",
        "Conditions": _join(cond.get("conditions", [])),
        "Interventions": interventions,
        "Primary Outcome Measures": _outcomes(outcomes.get("primaryOutcomes")),
        "Secondary Outcome Measures": _outcomes(outcomes.get("secondaryOutcomes")),
        "Other Outcome Measures": _outcomes(outcomes.get("otherOutcomes")),
        "Sponsor": lead.get("name"),
        "Collaborators": _join(c.get("name") for c in sponsor_mod.get("collaborators", [])),
        "Sex": elig.get("sex"),
        "Age": _join(elig.get("stdAges", []), sep=", "),
        "Phases": _join(design.get("phases", [])),
        "Enrollment": design.get("enrollmentInfo", {}).get("count"),
        "Funder Type": lead.get("class"),
        "Study Type": design.get("studyType"),
        "Study Design": _join(design_parts),
        "Other IDs": _join(other_ids),
        "Start Date": status.get("startDateStruct", {}).get("date"),
        "Primary Completion Date": status.get("primaryCompletionDateStruct", {}).get("date"),
        "Completion Date": status.get("completionDateStruct", {}).get("date"),
        "First Posted": status.get("studyFirstPostDateStruct", {}).get("date"),
        "Results First Posted": status.get("resultsFirstPostDateStruct", {}).get("date"),
        "Last Update Posted": status.get("lastUpdatePostDateStruct", {}).get("date"),
        "Locations": _join(locations),
        "Study Documents": _join(documents),
    }


def fetch_clinical_trials(params: dict, progress, max_studies: int = MAX_STUDIES_DEFAULT) -> pd.DataFrame:
    """Fetches clinical trials and returns one row per study with all CSV columns."""
    progress.write("Starting fetch...")

    try:
        studies = _fetch_studies_api(params, max_studies)
    except Exception as e:
        st.error(f"Error fetching data: {e}")
        return pd.DataFrame()

    if not studies:
        st.warning("No studies found for these search criteria.")
        return pd.DataFrame()

    if len(studies) >= max_studies:
        st.info(f"Stopped at {max_studies:,} studies. Too many results found (5,000 max). Try adding more filters or using specific keywords to narrow your search.")

    progress.write(f"Parsing {len(studies)} studies...")

    rows = [study_to_row(s) for s in studies]
    df = pd.DataFrame(rows, columns=CSV_COLUMNS)
    df["Enrollment"] = pd.to_numeric(df["Enrollment"], errors="coerce")

    progress.write(f"✅ Total studies ready: {len(df)}")
    return df
