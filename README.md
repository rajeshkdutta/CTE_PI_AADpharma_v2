# Clinical Trial Explorer

An interactive Streamlit application by AADpharma for querying, filtering, and ranking clinical studies directly from the clinicaltrial.gov.

## Features

- **Targeted API Search**: Query ClinicalTrials.gov by condition, intervention/drug, lead sponsor, keyword, and maximum study count.
- **Dynamic Post-Fetch Filtering**: Filter fetched trials across study status, intervention type (`DRUG`, `BIOLOGIC`, and other categories), and clinical trial attributes with dynamically updated dropdown options.
- **Molecule Ranking**: Analyze and rank candidate interventions across retrieved studies.
- **Interactive Data Inspection**: View full cell text on click and export filtered results.

## Project Structure

- `app.py` — Main Streamlit entry point and layout configuration
- `fetch_data.py` — ClinicalTrials.gov API client and query handling
- `data_loader.py` — Data ingestion, normalization, and caching
- `filters.py` — Dynamic column filtering logic
- `molecule_ranker.py` — Intervention and molecule ranking utilities
- `ui_components.py` — Sidebar API controls, filter widgets, and table components
- `utils.py` — Shared helper functions
- `aad_pharma_logo1.jpeg` — Application branding logo

## Local Setup

1. Install dependencies:
   ```bash
   pip install -r requirements.txt