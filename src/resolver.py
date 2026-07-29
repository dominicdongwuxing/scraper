"""Stage 3: resolve candidate names to VERIFIED website domains.

Reads from and writes to results.json; accumulates independent evidence 
that a human auditor would agree, and records that
evidence so any single result can be audited without re-running.

Per company:
  1. generate candidate domains (web search first if available, then
     pattern guesses like stadtwerke-soest.de),
  2. fetch each candidate, following redirects (a redirect to another
     domain is free intelligence about rebrands, e.g. DONG -> orsted.com),
  3. match the normalized company name against <title>, og:site_name and
     <h1>, and against the Impressum page — the legally required statement
     of the company's name in DACH countries, our strongest signal,
  4. score into: verified | likely | unresolved. Below the bar means
     unresolved, never a guess (accuracy over completeness).

Manual overrides (data/manual_overrides.json) win over everything and
must each carry a note explaining the human decision.
"""
from __future__ import annotations

import json
import socket
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from .constants import (
    EXCLUDE_DOMAINS,
    LEGAL_SUFFIXES,
    RESULTS_PATH,
    TLDS,
)
from .http_client import fetch
from .utils import load_results, save_results

# ---------------------------------------------------------------- matching

_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})


def normalize(text: str) -> str:
    """Lowercase, transliterate umlauts, drop legal suffixes & punctuation."""
    text = text.lower().translate(_UMLAUTS)
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    words = [w for w in text.split() if w not in LEGAL_SUFFIXES]
    return " ".join(words)


def name_match_score(name: str, text: str) -> float:
    """Fraction of the company-name tokens present in `text` (normalized)."""
    name_tokens = normalize(name).split()
    if not name_tokens or not text:
        return 0.0
    haystack = normalize(text)
    hit = sum(1 for t in name_tokens if t in haystack)
    return hit / len(name_tokens)


# ---------------------------------------------------- candidate generation

def _slugs(name: str) -> list[str]:
    norm = normalize(name)
    return list(dict.fromkeys([norm.replace(" ", "-"), norm.replace(" ", "")]))


def pattern_candidates(name: str) -> list[str]:
    return [slug + tld for slug in _slugs(name) for tld in TLDS if slug]


def dns_exists(domain: str) -> bool:
    """Cheap pre-filter: does this hostname resolve at all?"""
    try:
        socket.getaddrinfo(domain, 443)
        return True
    except socket.gaierror:
        return False


def search_candidates(name: str, max_results: int = 5) -> list[str]:
    """Top organic domains from a web search; empty list if unavailable.

    Uses the `ddgs` package (DuckDuckGo). Search can be rate-limited or
    blocked — treat it as best-effort and fall back to pattern guesses.
    """
    try:
        from ddgs import DDGS  # type: ignore
    except ImportError:
        return []
    try:
        with DDGS() as ddgs:
            results = ddgs.text(f'"{name}" offizielle Website', max_results=max_results)
        domains = []
        for r in results or []:
            host = urlparse(r.get("href", "")).netloc.removeprefix("www.")
            # rough heuristic to get domain from url (won't work for e.x. co.uk)
            base = ".".join(host.split(".")[-2:])
            if host and base not in EXCLUDE_DOMAINS:
                domains.append(host)
        return list(set(domains))
    except Exception as exc:
        print(f"Search failed: {exc}")
        return []


# ------------------------------------------------------------ verification

def _extract_signals(html: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    og = soup.find("meta", property="og:site_name")
    h1 = soup.find("h1")
    impressum = soup.find("a", href=re.compile(r"impressum", re.I)) or \
        soup.find("a", string=re.compile(r"impressum", re.I))
    return {
        "title": soup.title.get_text(strip=True) if soup.title else "",
        "og_site_name": og.get("content", "") if og else "",
        "h1": h1.get_text(strip=True) if h1 else "",
        "impressum_href": impressum.get("href") if impressum else None,
    }


def verify_domain(name: str, domain: str) -> dict | None:
    """Return an evidence dict if `domain` plausibly belongs to `name`."""
    result = fetch(f"https://{domain}")
    if not result.ok:
        www = f"www.{domain}"
        if dns_exists(www):
            result = fetch(f"https://{www}")
    if not result.ok or not result.text:
        return None

    signals = _extract_signals(result.text)
    scores = {field: name_match_score(name, signals[field])
              for field in ("title", "og_site_name", "h1")}

    best_field = max(scores, key=scores.get)
    homepage_score = scores[best_field]

    impressum_score = 0.0
    if homepage_score < 0.8 and signals["impressum_href"]:
        imp = fetch(urljoin(result.final_url, signals["impressum_href"]))
        if imp.ok and imp.text:
            imp_text = BeautifulSoup(imp.text, "html.parser").get_text(" ", strip=True)
            impressum_score = name_match_score(name, imp_text[:5000])

    if impressum_score >= 0.8 or homepage_score >= 0.8:
        status = "verified"
    elif max(impressum_score, homepage_score) >= 0.5:
        status = "likely"
    else:
        return None

    final_host = urlparse(result.final_url).netloc.removeprefix("www.")
    return {
        "domain": final_host,  # the REAL domain after redirects
        "status": status,
        "verification": {
            "final_url": result.final_url,
            "matched_on": ("impressum" if impressum_score >= homepage_score
                           else best_field),
            "homepage_score": round(homepage_score, 2),
            "impressum_score": round(impressum_score, 2),
            "matched_text": signals[best_field][:120],
        },
    }


# -------------------------------------------------------------- orchestrate

def _evidence_score(evidence: dict) -> float:
    v = evidence["verification"]
    return max(v["homepage_score"], v["impressum_score"])


def resolve_one(name: str, use_search: bool = True) -> dict:
    tried: list[str] = []
    limit = 10
    best = None

    search = (search_candidates(name) if use_search else []) or []
    for domain in search:
        if len(tried) >= limit:
            break
        tried.append(domain)
        evidence = verify_domain(name, domain)
        if evidence and (best is None or _evidence_score(evidence) > _evidence_score(best)):
            best = evidence
            if best["status"] == "verified":
                return best

    if best is None or best["status"] != "verified":
        patterns = [c for c in pattern_candidates(name)
                    if c not in tried and dns_exists(c)]
        for domain in patterns:
            if len(tried) >= limit:
                break
            tried.append(domain)
            evidence = verify_domain(name, domain)
            if evidence and (best is None or _evidence_score(evidence) > _evidence_score(best)):
                best = evidence
                if best["status"] == "verified":
                    break

    if best:
        return best
    return {"domain": None, "status": "unresolved",
            "verification": {"candidates_tried": tried}}


def run(in_path: Path | str = RESULTS_PATH,
        out_path: Path | str = RESULTS_PATH,
        overrides_path: str = "data/manual_overrides.json",
        limit: int | None = None,
        use_search: bool = True) -> dict:
    payload = load_results(in_path)
    candidates = payload["companies"]
    overrides = {}
    if Path(overrides_path).exists():
        overrides = json.loads(Path(overrides_path).read_text(encoding="utf-8"))

    to_resolve = candidates[:limit] if limit else candidates
    for i, entry in enumerate(to_resolve):
        name = entry["candidate_name"]
        if name in overrides:
            resolved = {"domain": overrides[name]["domain"], "status": "verified",
                        "verification": {"matched_on": "manual_override",
                                         "note": overrides[name].get("note", "")}}
        elif not name:
            resolved = {"domain": None, "status": "unresolved",
                        "verification": {"note": "filename yielded no name"}}
        else:
            resolved = resolve_one(name, use_search=use_search)
        print(f"  [{i + 1}/{len(to_resolve)}] {name!r} -> "
              f"{resolved['status']}: {resolved['domain']}")
        entry["domain"] = resolved["domain"]
        entry["status"] = resolved["status"]
        entry["verification"] = resolved["verification"]

    counts = {s: sum(1 for c in to_resolve if c["status"] == s)
              for s in ("verified", "likely", "unresolved")}
    payload["resolved_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    payload["count"] = {"total_logos": len(candidates), **counts}
    out = save_results(payload, out_path)
    print(f"stage 3: wrote {len(to_resolve)} entries -> {out}  {counts}")
    return payload
