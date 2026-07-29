"""Stage 2: turn logo filenames into candidate company names.

Reads from and writes to results.json; regex parses 200+ logos using their filenames. 

Filenames look like:

    Asset_Logo_0016_BASF-Logo_bw.png
    Asset_Logo_0102_Gemeindewerke_Haßloch_neu.png
    GWG Pure Energie_NEU-freigestellt.png

The stage is conservative: it never invents a name. Anything suspicious
is flagged for the manual eyeball pass rather than silently "fixed".
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path

from .constants import NOISE_TOKENS, RESULTS_PATH
from .utils import load_results, save_results
EXT_RE = re.compile(r"\.(png|jpe?g|svg|gif|webp)$", re.I)
PREFIX_RE = re.compile(r"^Asset_Logo_\d+_")
DIMENSIONS_RE = re.compile(r"\b\d{2,4}x\d{2,4}\b")
YEAR_RE = re.compile(r"\b(19|20)\d\d\b")
# "eichsfeldwerke2" -> "eichsfeldwerke", but keep genuine names like DEW21
STRAY_DIGIT_RE = re.compile(r"^([A-Za-zÄÖÜäöüß]{7,})\d$")


def clean_filename(filename: str) -> str:
    stem = EXT_RE.sub("", filename)
    stem = PREFIX_RE.sub("", stem)
    # normalize separators first to avoid \b word boundaries never matching 
    # when cleaning the noise tokens
    # "_neu"-style suffixes ("_" is a word character in regex)
    stem = re.sub(r"[_\-]+", " ", stem)
    stem = DIMENSIONS_RE.sub(" ", stem)
    stem = YEAR_RE.sub(" ", stem)
    words = []
    for w in stem.split():
        if w.lower() in NOISE_TOKENS:
            continue
        m = STRAY_DIGIT_RE.match(w)
        words.append(m.group(1) if m else w)
    return " ".join(words)


def confidence_hint(name: str) -> str:
    """Rough triage used to prioritise the manual review pass."""
    if not name:
        return "empty"
    if len(name) <= 4 and " " not in name:
        return "low-acronym"        # AVU, LVV, bze: high collision risk
    if any(tok in name.lower() for tok in ("tochter", "gruppe", "holding")):
        return "check-subsidiary"   # e.g. "... Veriovox Tochter"
    return "normal"


def run(in_path: Path | str = RESULTS_PATH,
        out_path: Path | str = RESULTS_PATH) -> list[dict]:
    payload = load_results(in_path)
    candidates = []
    for entry in payload["companies"]:
        logo = entry["logo"]
        name = clean_filename(logo["filename"])
        entry["candidate_name"] = name
        entry["confidence_hint"] = confidence_hint(name)
        entry["domain"] = None
        entry["status"] = None
        entry["verification"] = None
        candidates.append(entry)

    empty = [c for c in candidates if not c["candidate_name"]]
    if empty:
        print(f"stage 2: WARNING — {len(empty)} filenames cleaned to nothing:")
        for c in empty:
            print(f"    {c['logo']['filename']}")

    payload["identified_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    out = save_results(payload, out_path)
    hints = {h: sum(1 for c in candidates if c["confidence_hint"] == h)
             for h in ("normal", "low-acronym", "check-subsidiary", "empty")}
    print(f"stage 2: wrote {len(candidates)} candidates -> {out}  {hints}")
    return candidates
