# Logo Scraper

Scrapes the customer logos from [cronos.de/referenzen](https://www.cronos.de/referenzen),
identifies the company behind each logo, and resolves each company to a
**verified** website domain. Output: `output/results.json`.

## Setup

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# run the whole pipeline against the live page
python -m src.main all

# or iterate stage by stage
python -m src.main scrape
python -m src.main identify
python -m src.main resolve --limit 20     # start small; --no-search for pattern guesses only
```

## Approach

A three-stage pipeline; each stage updates `output/results.json` so the full dataset can be re-run, inspected and cached in one place.

**Stage 1 — scrape** (`src/scraper.py`).

Use a single GET to retrieve the server-side rendered HTML content. Logo images are selected by their storage path (`/files/Alle Kundenlogos/`), and we store the logos as potential companies with the image url and file name in the result.

**Stage 2 — identify** (`src/identifier.py`).

Process the previous result file to identify company names. All logos have filenames encoding the company names (`Asset_Logo_0016_BASF-Logo_bw.png`). We do string processing with regex to clean and identify potential company names with confidence hint (`low-acronym`, `check-subsidiary, normal`) to note for manual check.

**Stage 3 — resolve & verify** (`src/resolver.py`). Work on top on result file to resolve domain names from company names. Per company: we generate candidate domains (web search first, pattern guesses like `stadtwerke-soest.de` as fallback), fetch each site, then match the normalized name against the page `<title>`, `og:site_name`,`<h1>` — and against the **Impressum** page, the legally required statement of the company name in DACH countries. Results are scored `verified` / `likely` / `unresolved`.

## Accuracy over completeness

If a candidate name fails all verification standards, we mark it as `"status": "unresolved"` instead of guessing.

## Trade-offs & manual fallbacks

- **Filename parsing over logo-image recognition.** Image filenames already contain the names; visual logo matching would be _weaker_ evidence (logos have variants and redesigns), and takes longer (a task focused more on image recognition).  
  Given more time: build an image recognition agent to process and verify in parallel to the string-based approach.
- **Identify with string & note down confidence hints.** We process the file name strings with reasonable regex patterns and note down the hints (`low-acronym, check-subsidiary, normal`) to prepare for later manual work.
- **Resolve with optional web search (DuckDuckGo via** `ddgs`**) and fallback to pattern guesses**. We do an optional DuckDuckGo search (optional `--no-search`) for domain candidates; or construct potential domain names from companies names with common domain patterns.
- **Verify carefully over fast time**: We visit each potential site and develop scoring standards based on string matching of the candidate websites to get the best candidate, also using Impressum page since German-speaking DACH websites are required to register. We leave the program running as a take home assignment.
- **Politeness over risk**: we additionally check robots.txt for potential restrictions
- **Scope**: the success-story sections contain ~20 further customer logos (partially overlapping the gallery) that are out of scope for now.

## Repo layout

```
src/http_client.py   HTTP fetch + cronos.de disk cache
src/constants.py     project-wide constants
src/utils.py         shared helpers (results.json I/O)
src/scraper.py       stage 1: page -> results.json (logo metadata)
src/identifier.py    stage 2: filenames -> results.json (+ candidate names)
src/resolver.py      stage 3: names -> results.json (+ verified domains)
src/main.py          CLI orchestration
data/                manual overrides
```
