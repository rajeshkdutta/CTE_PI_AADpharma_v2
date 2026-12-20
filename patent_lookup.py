from __future__ import annotations

import os
from pathlib import Path
import pandas as pd
import requests
import streamlit as st

OPENFDA_ORANGE_BOOK_URL = "https://api.fda.gov/drug/orangebook.json"


@st.cache_data(ttl=86400, show_spinner=False)
def load_book_cache(csv_path: str) -> pd.DataFrame:
    """Load pre-downloaded Orange Book or Purple Book CSV/Parquet cache if present."""
    path = Path(csv_path)
    if not path.exists():
        return pd.DataFrame()
    if path.suffix.lower() == ".parquet":
        return pd.read_parquet(path)
    return pd.read_csv(path, dtype=str).fillna("")


@st.cache_data(ttl=3600, show_spinner=False)
@st.cache_data(ttl=3600, show_spinner=False)
def search_openfda_orange_book(synonyms: list[str], limit: int = 10) -> pd.DataFrame:
    """Query the live openFDA Orange Book REST API using resolved drug synonyms."""
    terms: list[str] = []
    for s in synonyms[:6]:
        cleaned = s.split("(")[0].replace("?", "").strip()
        if len(cleaned) >= 3 and cleaned.lower() not in {t.lower() for t in terms}:
            terms.append(cleaned)

    if not terms:
        return pd.DataFrame()

    api_key = os.getenv("OPENFDA_API_KEY", "").strip()
    headers = {"User-Agent": "AADpharma/1.0"}

    # Try each cleaned synonym directly so one odd alias (e.g. CAS no.) doesn't break the query
    rows: list[dict[str, str]] = []
    seen_appl: set[str] = set()

    for term in terms:
        safe = term.replace('"', "").replace(" ", "+")
        for field in ("products.active_ingredient", "products.trade_name", "openfda.generic_name", "openfda.brand_name"):
            url = f'{OPENFDA_ORANGE_BOOK_URL}?search={field}:"{safe}"&limit={limit}'
            if api_key:
                url = f"{url}&api_key={api_key}"
            try:
                resp = requests.get(url, headers=headers, timeout=10)
            except requests.RequestException:
                continue

            if resp.status_code != 200:
                continue

            for rec in resp.json().get("results", []):
                products = rec.get("products", [])
                if not products:
                    continue
                prod = products[0]
                appl_no = str(prod.get("appl_no", ""))
                if appl_no in seen_appl:
                    continue
                seen_appl.add(appl_no)
                rows.append(
                    {
                        "Source": "FDA Orange Book (Live)",
                        "Appl No.": appl_no,
                        "Trade Name": str(prod.get("trade_name", "")),
                        "Active Ingredient": str(prod.get("active_ingredient", "")),
                        "Dosage / Route": str(prod.get("df_route", "")),
                        "Applicant": str(prod.get("applicant", "")),
                        "Approval Date": str(prod.get("approval_date", "")),
                        "TE Code": str(prod.get("therapeutic_equivalence_codes", "")),
                    }
                )
            if rows:
                return pd.DataFrame(rows)

    return pd.DataFrame(rows)



def match_book_records(synonyms: list[str], cache_dir: str = "data/patents") -> pd.DataFrame:
    """Query live openFDA Orange Book API, plus local Purple/Orange Book CSV caches if present."""
    frames: list[pd.DataFrame] = []

    # 1. Live openFDA Orange Book API (small molecules & peptides like Tirzepatide)
    live_ob = search_openfda_orange_book(synonyms)
    if not live_ob.empty:
        frames.append(live_ob)

    # 2. Local Purple Book / Orange Book CSV fallback (for biologics / BLAs)
    terms = [s.split("(")[0].replace("?", "").strip().lower() for s in synonyms if len(s.strip()) >= 3]
    for fname, source in [
        ("purple_book_biologics.csv", "FDA Purple Book (Local)"),
        ("purple_book.csv", "FDA Purple Book (Local)"),
        ("orange_book_products.csv", "FDA Orange Book (Local)"),
    ]:
        df = load_book_cache(os.path.join(cache_dir, fname))
        if df.empty:
            continue
        text_cols = [
            c for c in df.columns
            if any(k in c.lower() for k in ("ingredient", "name", "proper", "appl", "bla"))
        ]
        if not text_cols:
            continue
        blob = df[text_cols].agg(" ".join, axis=1).str.lower()
        mask = pd.Series(False, index=df.index)
        for t in terms[:12]:
            mask = mask | blob.str.contains(t, regex=False)
        hit = df[mask].copy()
        if not hit.empty:
            hit.insert(0, "Source", source)
            frames.append(hit)

    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


@st.cache_data(ttl=3600, show_spinner=False)
def search_uspto_odp(synonyms: list[str], sponsor: str = "", rows: int = 15) -> pd.DataFrame:
    """Optional USPTO Open Data Portal query when USPTO_ODP_API_KEY is set."""
    api_key = os.getenv("USPTO_ODP_API_KEY", "").strip()
    if not api_key or not synonyms:
        return pd.DataFrame()

    quoted = " OR ".join(f'"{t.split("(")[0].strip()}"' for t in synonyms[:5])
    q = f"({quoted})"
    if sponsor.strip():
        q = f'{q} AND "{sponsor.strip()}"'

    try:
        resp = requests.get(
            "https://api.uspto.gov/api/v1/patent/applications/search",
            headers={"X-API-KEY": api_key},
            params={"q": q, "offset": 0, "limit": rows},
            timeout=10,
        )
        if resp.status_code != 200:
            return pd.DataFrame()
        docs = resp.json().get("patentFileWrapperDataBag", [])
        records = []
        for d in docs:
            meta = d.get("applicationMetaData", {})
            records.append(
                {
                    "App / Patent No.": d.get("applicationNumberText", ""),
                    "Title": meta.get("inventionTitle", ""),
                    "Filing Date": meta.get("filingDate", ""),
                    "Status": meta.get("applicationStatusDescriptionText", ""),
                }
            )
        return pd.DataFrame(records)
    except requests.RequestException:
        return pd.DataFrame()
