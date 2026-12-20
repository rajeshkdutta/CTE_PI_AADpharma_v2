import calendar
import re

import feedparser
import requests
import streamlit as st

RSS_FEEDS = {
    "Business Wire Pharma": "https://feed.businesswire.com/rss/home/?rss=G1QFDERJXkJeGFNWWg==",
    "PR Newswire Biotech": "https://www.prnewswire.com/rss/health/biotechnology-news.rss",
    "GlobeNewswire Biotech": "https://www.globenewswire.com/RssFeed/industry/4573-Biotechnology/feedTitle/GlobeNewswire%20-%20Industry%20News%20on%20Biotechnology",
    "GlobeNewswire Pharma": "https://www.globenewswire.com/RssFeed/industry/4577-Pharmaceuticals/feedTitle/GlobeNewswire%20-%20Industry%20News%20on%20Pharmaceuticals",
    "BioPharma Dive": "https://www.biopharmadive.com/feeds/news",
}

_REQUEST_HEADERS = {
    "User-Agent": "AADPharmaExplorer/1.0 (contact@aadpharma.app)",
    "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
}

_NON_LATIN_RE = re.compile(
    r"[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af\u0400-\u04ff\u0600-\u06ff]"
)

_NON_ENGLISH_PREFIXES = (
    "resumen:",
    "riassunto:",
    "résumé:",
    "zusammenfassung:",
)

_NON_ENGLISH_STOPWORDS = {
    "der", "die", "das", "und", "von", "für", "mit", "über", "erwirbt",
    "le", "la", "les", "des", "une", "pour", "avec", "dans", "sur",
    "el", "los", "las", "una", "con", "para", "por", "del", "adquiere", "resumen",
    "il", "gli", "della", "degli", "delle", "per", "riassunto", "riceve", "rileva",
    "di", "da", "e", "o", "en", "y", "de",
}

_ENGLISH_STOPWORDS = {
    "the", "and", "for", "with", "from", "that", "this", "will", "has",
    "announces", "announced", "reports", "reported", "phase", "fda",
    "clinical", "trial", "data", "study", "patients", "partner", "partnership",
    "approval", "designation", "therapy", "biotech", "pharma", "to", "in", "of",
}

_CORP_SUFFIXES = re.compile(
    r"\b(inc|inc\.|llc|ltd|ltd\.|corp|corp\.|co\.|plc|therapeutics|pharmaceuticals|biosciences|biopharma|pharma)\b",
    re.IGNORECASE,
)

_GENERIC_INTERVENTIONS = {
    "DRUG", "BIOLOGIC", "OTHER", "DEVICE", "PROCEDURE",
    "GENETIC", "DIETARY_SUPPLEMENT", "BEHAVIORAL",
    "PLACEBO", "SALINE", "CONTROL", "SHAM",
    "STANDARD OF CARE", "SOC", "NO INTERVENTION", "OBSERVATIONAL",
}


def _clean_html(text: str) -> str:
    return re.sub(r"<[^>]+>", " ", text or "").strip()


def _split_clean(raw: str) -> list[str]:
    out = []
    # Also split on parentheses so "pembrolizumab (Keytruda)" yields both names
    for part in re.split(r"[|;,:()]", str(raw or "")):
        part = part.strip(" .,:-")
        if part and part.upper() not in _GENERIC_INTERVENTIONS:
            out.append(part)
    return out



def is_likely_english(title: str, summary: str = "") -> bool:
    text = f"{title} {summary}".strip()
    if not text or _NON_LATIN_RE.search(text):
        return False

    if title.strip().lower().startswith(_NON_ENGLISH_PREFIXES):
        return False

    words = re.findall(r"[a-zA-ZÀ-ÿ]+", text.lower())
    if not words:
        return False

    non_en_hits = sum(1 for w in words if w in _NON_ENGLISH_STOPWORDS)
    en_hits = sum(1 for w in words if w in _ENGLISH_STOPWORDS)
    return en_hits >= 2 and (non_en_hits == 0 or en_hits > non_en_hits * 2)


@st.cache_data(ttl=900, show_spinner=False)
def fetch_rss_items(
    feed_urls: tuple[tuple[str, str], ...],
    limit_per_feed: int = 50,  # raised from 25 so recent matches aren't sliced off
) -> list[dict]:
    items = []
    seen_links = set()

    for source_name, url in feed_urls:
        try:
            resp = requests.get(url, headers=_REQUEST_HEADERS, timeout=15)
            if resp.status_code != 200:
                continue
            parsed = feedparser.parse(resp.content)
        except Exception:
            continue

        for entry in parsed.entries[:limit_per_feed]:
            title = _clean_html(entry.get("title", ""))
            summary = _clean_html(entry.get("summary", entry.get("description", "")))
            link = entry.get("link", "").strip()

            if not is_likely_english(title, summary):
                continue
            if link and link in seen_links:
                continue
            if link:
                seen_links.add(link)

            time_struct = entry.get("published_parsed") or entry.get("updated_parsed")
            timestamp = calendar.timegm(time_struct) if time_struct else 0

            items.append(
                {
                    "source": source_name,
                    "title": title,
                    "summary": summary,
                    "published": entry.get("published", entry.get("updated", "")),
                    "link": link,
                    "timestamp": timestamp,
                }
            )

    items.sort(key=lambda x: x["timestamp"], reverse=True)
    return items


def _matches_term(term: str, text: str) -> bool:
    # Match when bounded by non-alphanumeric chars (handles hyphens, parens, punctuation)
    pattern = rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])"
    return bool(re.search(pattern, text))


def match_rss_to_trial(
    items: list[dict],
    selected_trial: dict | None,
) -> list[dict]:
    """Rank RSS items by NCT ID -> Intervention/Drug -> Sponsor + Condition."""
    if not selected_trial or not items:
        return []

    nct = str(selected_trial.get("NCT Number") or "").strip().lower()
    interventions = [
        i.lower()
        for i in _split_clean(selected_trial.get("Interventions", ""))
        if len(i) >= 3
    ]
    conditions = [
        c.lower()
        for c in _split_clean(selected_trial.get("Conditions", ""))
        if len(c) >= 4
    ]
    sponsors = [
        _CORP_SUFFIXES.sub("", s).strip(" ,.").lower()
        for s in _split_clean(selected_trial.get("Sponsor", ""))
    ]
    sponsors = [s for s in sponsors if len(s) >= 3]

    scored = []
    for item in items:
        text = f"{item.get('title', '')} {item.get('summary', '')}".lower()
        score = 0

        if nct and nct in text:
            score = 15
        elif any(_matches_term(intr, text) for intr in interventions):
            score = 10
        elif any(s in text for s in sponsors) and any(c in text for c in conditions):
            score = 4

        if score > 0:
            scored.append((score, item["timestamp"], item))

    scored.sort(key=lambda pair: (pair[0], pair[1]), reverse=True)
    return [item for _, _, item in scored]
