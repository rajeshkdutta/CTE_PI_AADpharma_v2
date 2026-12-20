import truststore
truststore.inject_into_ssl()

import requests
import time
import streamlit as st
import re
import time
from collections import deque
from typing import Dict, List, Optional

import certifi
import requests
from bs4 import BeautifulSoup


class SecEdgarClient:
    """Rate-limited SEC EDGAR client enforcing custom User-Agent and <=10 req/sec."""

    EFTS_SEARCH_URL = "https://efts.sec.gov/LATEST/search-index"
    ARCHIVES_BASE_URL = "https://www.sec.gov/Archives/edgar/data"

    def __init__(self, user_agent: str, max_requests_per_sec: int = 8):
        if not user_agent or "@" not in user_agent:
            raise ValueError(
                "SEC requires a descriptive User-Agent with contact email, "
                "e.g., 'AADPharmaExplorer research@example.com'"
            )
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": user_agent,
            "Accept-Encoding": "gzip, deflate",
        })
        self.max_requests_per_sec = max_requests_per_sec
        self._request_timestamps: deque = deque()

    def _throttle(self) -> None:
        """Enforce rate limit safely below SEC's 10 req/sec cap."""
        now = time.monotonic()
        while self._request_timestamps and now - self._request_timestamps[0] >= 1.0:
            self._request_timestamps.popleft()

        if len(self._request_timestamps) >= self.max_requests_per_sec:
            sleep_time = 1.0 - (now - self._request_timestamps[0])
            if sleep_time > 0:
                time.sleep(sleep_time)

        self._request_timestamps.append(time.monotonic())

    def get(self, url: str, params: Optional[Dict] = None) -> requests.Response:
        """Perform a rate-limited HTTP GET request."""
        self._throttle()
        response = self.session.get(
            url, params=params, timeout=30, verify=certifi.where()
        )
        response.raise_for_status()
        return response


def _build_archive_url(cik: str, accession_number: str, filename: str) -> str:
    """Construct the direct SEC Archives URL for a filing attachment."""
    clean_cik = str(int(cik))  # Strip leading zeros
    clean_accession = accession_number.replace("-", "")
    return f"{SecEdgarClient.ARCHIVES_BASE_URL}/{clean_cik}/{clean_accession}/{filename}"


def _extract_clean_text(html_content: str) -> str:
    """Strip HTML boilerplate/tables formatting and normalize whitespace."""
    soup = BeautifulSoup(html_content, "html.parser")

    for tag in soup(["script", "style", "head", "meta", "noscript"]):
        tag.decompose()

    # Preserve paragraph and block breaks cleanly
    raw_text = soup.get_text(separator="\n")
    lines = [re.sub(r"\s+", " ", line).strip() for line in raw_text.splitlines()]
    non_empty_lines = [line for line in lines if line]
    return "\n\n".join(non_empty_lines)


def fetch_8k_exhibit_99_1(
    search_term: str,
    user_agent: str,
    forms: str = "8-K,6-K",
    max_results: int = 10,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> List[Dict[str, str]]:
    """
    Search SEC EDGAR EFTS for a drug/sponsor/NCT term, retrieve matching Exhibit 99.1
    HTML documents from Form 8-K/6-K filings, and extract clean text.

    Args:
        search_term: Keyword phrase (e.g., "elobixibat", "NCT04006145", "Albireo").
        user_agent: Required SEC format 'AppName contact@domain.com'.
        forms: Comma-separated SEC form types (default '8-K,6-K').
        max_results: Maximum number of Exhibit 99.1 documents to fetch.
        start_date: Optional YYYY-MM-DD lower bound on filing date.
        end_date: Optional YYYY-MM-DD upper bound on filing date.

    Returns:
        List of dictionaries containing metadata, archive URL, and extracted clean text.
    """
    client = SecEdgarClient(user_agent=user_agent)

    params: Dict[str, str] = {
        "q": f'"{search_term}"',
        "forms": forms,
    }
    if start_date and end_date:
        params["dateRange"] = "custom"
        params["startdt"] = start_date
        params["enddt"] = end_date

    search_resp = client.get(client.EFTS_SEARCH_URL, params=params).json()
    hits = search_resp.get("hits", {}).get("hits", [])

    extracted_exhibits: List[Dict[str, str]] = []
    seen_urls = set()

    for hit in hits:
        if len(extracted_exhibits) >= max_results:
            break

        source = hit.get("_source", {})
        hit_id = hit.get("_id", "")  # Format: "<accession_number>:<filename>"
        if ":" not in hit_id:
            continue

        accession_number, filename = hit_id.split(":", 1)
        file_type = str(source.get("file_type", "")).upper()

        # Keep only Exhibit 99 / 99.1 press release files
        is_ex99 = "99" in file_type or re.search(r"ex[-_]?99", filename, re.IGNORECASE)
        if not is_ex99 or not filename.lower().endswith((".htm", ".html")):
            continue

        ciks = source.get("ciks", [])
        if not ciks:
            continue

        doc_url = _build_archive_url(ciks[0], accession_number, filename)
        if doc_url in seen_urls:
            continue
        seen_urls.add(doc_url)

        html_resp = client.get(doc_url)
        clean_text = _extract_clean_text(html_resp.text)

        display_names = source.get("display_names", [])
        entity_name = display_names[0] if display_names else f"CIK {ciks[0]}"

        extracted_exhibits.append(
            {
                "entity_name": entity_name,
                "cik": ciks[0],
                "form": source.get("form", ""),
                "file_date": source.get("file_date", ""),
                "accession_number": accession_number,
                "filename": filename,
                "url": doc_url,
                "text": clean_text,
            }
        )

        # Sort results by filing date, newest first
    extracted_exhibits.sort(
        key=lambda x: x.get("file_date", ""),
        reverse=True
    )

    return extracted_exhibits


# Example usage
if __name__ == "__main__":
    results = fetch_8k_exhibit_99_1(
        search_term="elobixibat",
        user_agent="AADPharmaClinicalExplorer contact@aadpharma.org",
        max_results=3,
    )

    for item in results:
        print(f"[{item['file_date']}] {item['entity_name']} ({item['form']})")
        print(f"URL: {item['url']}")
        print(f"Preview: {item['text'][:400]}...\n")
