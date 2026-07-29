"""Project-wide constants."""
from pathlib import Path

# output
RESULTS_PATH = Path("output/results.json")

# scraper
PAGE_URL = "https://www.cronos.de/referenzen"
LOGO_PATH_MARKER = "Kundenlogos"  # distinctive, encoding-proof fragment

# http_client
CACHE_DIR = Path(".cache")
CACHE_HOST = "cronos.de"  # only cache scrape-source responses
USER_AGENT = (
    "cronos-referenzen-scraper/0.1 (take-home assignment; one-off run; "
    "contact: wuxing.dong@biie.ai)"
)
TIMEOUT_S = (3, 5)  # (connect, read) seconds for HTTP requests

# identifier
NOISE_TOKENS = {
    "logo", "neu", "rgb", "cmyk", "bw", "web", "claim", "claimde", "4c",
    "co", "l", "de", "weiss", "freigestellt", "aktuelles",
}

# resolver
TLDS = [".de", ".com", ".ch", ".at"]  # clientele is DACH-heavy
EXCLUDE_DOMAINS = {
    "wikipedia.org", "linkedin.com", "xing.com", "facebook.com",
    "northdata.de", "kununu.com", "instagram.com", "youtube.com",
    "firmenwissen.de", "unternehmensregister.de", "creditreform.de",
}
LEGAL_SUFFIXES = {"gmbh", "ag", "se", "kg", "mbh", "ohg", "ev", "e.v.", "co"}
