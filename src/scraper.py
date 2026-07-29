"""Stage 1: scrape the logo <img> elements from cronos.de/referenzen.

Retrieve server-rendered HTML content from cronos.de/referenzen
Extract logo <img> elements from the HTML content.
Identify logos by their src path (under /files/Alle Kundenlogos/).
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote, urljoin

from bs4 import BeautifulSoup

from .constants import LOGO_PATH_MARKER, PAGE_URL, RESULTS_PATH
from .http_client import fetch, robots_allowed
from .utils import save_results


def parse_logos(html: str, base_url: str = PAGE_URL) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    logos = []
    for img in soup.select("img"):
        src = img.get("src") or ""
        if LOGO_PATH_MARKER not in src:
            continue
        logos.append({
            "image_url": urljoin(base_url, src),
            "filename": unquote(src.split("/")[-1]),
            "alt": (img.get("alt") or "").strip() or None,
        })

    # dedupe on URL, preserve order
    seen: set[str] = set()
    logos = [l for l in logos if not (l["image_url"] in seen or seen.add(l["image_url"]))]
    return logos


def run(out_path: Path | str = RESULTS_PATH) -> list[dict]:
    allowed = robots_allowed(PAGE_URL)
    if allowed is False:
        raise RuntimeError(
            f"robots.txt disallows fetching {PAGE_URL} for our user-agent — aborting."
        )
    if allowed is None:
        print("note: no robots.txt reachable; proceeding (treated as unrestricted)")
    result = fetch(PAGE_URL)
    if not result.ok:
        raise RuntimeError(f"could not fetch {PAGE_URL}: {result.error or result.status}")
    html = result.text
    source = result.final_url

    logos = parse_logos(html)
    payload = {
        "source": source,
        "scraped_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "identified_at": None,
        "resolved_at": None,
        "count": {"total_logos": len(logos)},
        "companies": [{"logo": logo} for logo in logos],
    }
    out = save_results(payload, out_path)
    print(f"stage 1: wrote {len(logos)} logos -> {out}")
    return logos
