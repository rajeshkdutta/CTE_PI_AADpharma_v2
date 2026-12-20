from __future__ import annotations

import os
from pathlib import Path
import pandas as pd
import requests
import streamlit as st


@st.cache_data(ttl=86400, show_spinner=False)
def load_book_cache(csv_path: str) -> pd.DataFrame:
    """Load pre-downloaded Orange Book or Purple Book CSV/Parquet cache if present."""
    path = Path(csv_path)
    if not path.exists():
        return pd.DataFrame()
    if path.suffix.lower() == ".parquet":
        return pd.read_parquet(path)
    return pd.read_csv(path, dtype=str).fillna("")


def match_book_records(synonyms: list[str], cache_dir: str = "data/patents") -> pd.DataFrame:
    """Match resolved synonyms against local FDA Orange Book / Purple Book extracts."""
    frames: list[pd.DataFrame] = []
    terms = [s.lower() for s in synonyms if len(s.strip()) >= 3]
    if not terms:
        return pd.DataFrame()

    for fname, source in [
        ("orange_book_products.csv", "FDA Orange Book"),
        ("purple_book_biologics.csv", "FDA Purple Book"),
        ("purple_book.csv", "FDA Purple Book"),
    ]:
        df = load_book_cache(os.path.join(cache_dir, fname))
        if df.empty:
            continue
        text_cols = [
            c for c in df.columns
            if any(k in c.lower() for k in ("ingredient", "name", "proper", "appl"))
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

    quoted = " OR ".join(f'"{t}"' for t in synonyms[:5])
    q = f"({quoted})"
    if sponsor.strip():
        q = f'{q} AND "{sponsor.strip()}"'

    try:
        resp = requests.get(
            "https://api.uspto.gov/api/v1/patent/applications/search",
            headers={"X-API-KEY": api_key},
            params={"q": q, "rows": rows},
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
