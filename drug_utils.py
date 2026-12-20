from __future__ import annotations

import re
import requests
import streamlit as st

KNOWN_ALIASES: dict[str, list[str]] = {
    "BMS-986036": ["BMS-986036", "pegbelfermin", "ARX-618"],
    "ELOBIXIBAT": ["elobixibat", "AZD7806", "BY-14182"],
    "NAVTEMADLIN": ["navtemadlin", "AMG-232", "KRT-232"],
    "ODEVIXIBAT": ["odevixibat", "Bylvay", "A4250"],
}

SKIP_INTERVENTIONS: set[str] = {
    "placebo",
    "standard of care",
    "soc",
    "normal saline",
    "saline",
    "sham",
    "no intervention",
    "best supportive care",
}


def clean_term(term: str) -> str:
    return " ".join(str(term).strip().split())


def split_clean_interventions(
    raw_interventions: object,
    extra_skip: set[str] | None = None,
) -> list[str]:
    """Normalize trial interventions into deduplicated drug/biologic names.

    Splits on | ; , : ( ) so "pembrolizumab (Keytruda)" yields both names.
    """
    skip = {s.upper() for s in SKIP_INTERVENTIONS}
    if extra_skip:
        skip.update(s.upper() for s in extra_skip)

    if isinstance(raw_interventions, list):
        raw_str = "|".join(str(x) for x in raw_interventions)
    else:
        raw_str = str(raw_interventions or "")

    out: list[str] = []
    seen: set[str] = set()
    for part in re.split(r"[|;,:()]", raw_str):
        part = part.strip(" .,:-")
        if not part:
            continue
        upper = part.upper()
        if upper in {"DRUG", "BIOLOGICAL", "BIOLOGIC"} or upper in skip:
            continue
        if len(part) >= 3 and upper not in seen:
            seen.add(upper)
            out.append(part)
    return out


@st.cache_data(ttl=86400, show_spinner=False)
def resolve_drug_synonyms(query: str, extra_aliases: tuple[str, ...] = ()) -> list[str]:
    """Return deduplicated synonyms for small molecules, dev codes, and biologics."""
    base = clean_term(query)
    if not base:
        return []

    found: list[str] = [base]
    upper = base.upper()

    for key, aliases in KNOWN_ALIASES.items():
        if upper == key or any(upper == a.upper() for a in aliases):
            found.extend(aliases)

    found.extend(extra_aliases)

    try:
        url = (
            "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/"
            f"{requests.utils.quote(base)}/synonyms/JSON"
        )
        resp = requests.get(url, timeout=6)
        if resp.status_code == 200:
            info = resp.json().get("InformationList", {}).get("Information", [])
            if info:
                found.extend(info[0].get("Synonym", [])[:15])
    except requests.RequestException:
        pass

    try:
        resp = requests.get(
            "https://rxnav.nlm.nih.gov/REST/approximateTerm.json",
            params={"term": base, "maxEntries": 5},
            timeout=6,
        )
        if resp.status_code == 200:
            candidates = resp.json().get("approximateGroup", {}).get("candidate", [])
            rxcuis = [c.get("rxcui") for c in candidates if c.get("rxcui")]
            for rxcui in rxcuis[:2]:
                prop_resp = requests.get(
                    f"https://rxnav.nlm.nih.gov/REST/rxcui/{rxcui}/properties.json",
                    timeout=5,
                )
                if prop_resp.status_code == 200:
                    name = prop_resp.json().get("properties", {}).get("name")
                    if name:
                        found.append(name)
    except requests.RequestException:
        pass

    seen: set[str] = set()
    result: list[str] = []
    for item in found:
        cleaned = clean_term(item)
        key = cleaned.lower()
        if cleaned and key not in seen:
            seen.add(key)
            result.append(cleaned)
    return result


def get_synonyms_for_interventions(interventions: list[str]) -> dict[str, list[str]]:
    """Map each cleaned intervention to its resolved synonym list."""
    out: dict[str, list[str]] = {}
    for name in interventions:
        cleaned = clean_term(name)
        if cleaned:
            out[cleaned] = resolve_drug_synonyms(cleaned)
    return out
