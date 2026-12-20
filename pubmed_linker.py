import requests
import xml.etree.ElementTree as ET
from datetime import date

BASE_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"


def search_trial_publications(nct_number, max_results=5):
    """Retrieve recent PubMed publications explicitly linked to an NCT ID."""

    nct = str(nct_number).strip().upper()

    if len(nct) != 11 or not nct.startswith("NCT") or not nct[3:].isdigit():
        return []

    search_params = {
        "db": "pubmed",
        "term": f"clinicaltrials.gov/{nct}[SI]",
        "retmode": "json",
        "retmax": max_results,
        "sort": "pub+date",
    }

    response = requests.get(
        BASE_URL + "esearch.fcgi",
        params=search_params,
        timeout=20,
    )
    response.raise_for_status()

    pmids = response.json()["esearchresult"]["idlist"]

    if not pmids:
        return []

    fetch_params = {
        "db": "pubmed",
        "id": ",".join(pmids),
        "retmode": "xml",
    }

    response = requests.get(
        BASE_URL + "efetch.fcgi",
        params=fetch_params,
        timeout=30,
    )
    response.raise_for_status()

    root = ET.fromstring(response.content)
    publications = []

    for article in root.findall(".//PubmedArticle"):

        medline = article.find("MedlineCitation")
        article_data = medline.find("Article") if medline is not None else None

        if article_data is None:
            continue

        pmid = medline.findtext("PMID", "")

        title_element = article_data.find("ArticleTitle")
        title = (
            "".join(title_element.itertext())
            if title_element is not None else "Title unavailable"
        )

        # Abstract
        abstract_parts = []

        for section in article_data.findall(".//Abstract/AbstractText"):
            label = section.attrib.get("Label", "")
            text = "".join(section.itertext())

            abstract_parts.append(
                f"**{label}:** {text}" if label else text
            )

        abstract = "\n\n".join(abstract_parts)

        # Authors
        authors = []

        for author in article_data.findall(".//Author"):
            last = author.findtext("LastName", "")
            initials = author.findtext("Initials", "")

            if last:
                authors.append(f"{last} {initials}".strip())

        # Publication date
        pub_date = article_data.find(".//JournalIssue/PubDate")
        year = ""
        month = ""
        day = ""

        if pub_date is not None:
            year = pub_date.findtext("Year", "")
            month = pub_date.findtext("Month", "")
            day = pub_date.findtext("Day", "")

            if not year:
                medline_date = pub_date.findtext("MedlineDate", "")
                year = medline_date[:4] if medline_date else ""

        # DOI
        doi = ""

        for identifier in article.findall(".//ArticleId"):
            if identifier.attrib.get("IdType") == "doi":
                doi = identifier.text or ""
                break

        publications.append({
            "PMID": pmid,
            "Title": title,
            "Authors": ", ".join(authors[:5]),
            "Year": year,
            "Month": month,
            "Day": day,
            "Abstract": abstract,
            "DOI": doi,
            "PubMed_URL": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
        })

    return publications[:max_results]