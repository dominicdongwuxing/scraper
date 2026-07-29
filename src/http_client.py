"""HTTP fetching with local cache for cronos.de only.

All network access in the project goes through fetch() so that:
- every request carries an honest User-Agent,
- cronos.de responses are cached on disk (.cache/) for re-runs,
- resolver requests to company sites are never cached,
- failures are returned as data instead of raising.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, asdict
from pathlib import Path
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import requests

from .constants import CACHE_DIR, CACHE_HOST, TIMEOUT_S, USER_AGENT

_session = requests.Session()
_session.headers["User-Agent"] = USER_AGENT


@dataclass
class FetchResult:
    url: str
    final_url: str | None
    status: int | None
    text: str | None
    error: str | None = None
    from_cache: bool = False

    @property
    def ok(self) -> bool:
        return self.error is None and self.status is not None and self.status < 400


def _is_cacheable(url: str) -> bool:
    host = urlparse(url).netloc.removeprefix("www.")
    return host == CACHE_HOST


def _cache_path(url: str) -> Path:
    return CACHE_DIR / (hashlib.sha1(url.encode()).hexdigest() + ".json")


def fetch(url: str, use_cache: bool = True) -> FetchResult:
    """GET a URL; cache cronos.de responses locally."""
    cacheable = use_cache and _is_cacheable(url)
    cache_file = _cache_path(url) if cacheable else None
    if cacheable and cache_file.exists():
        data = json.loads(cache_file.read_text(encoding="utf-8"))
        return FetchResult(**{**data, "from_cache": True})

    try:
        resp = _session.get(url, timeout=TIMEOUT_S, allow_redirects=True)
        result = FetchResult(
            url=url,
            final_url=resp.url,
            status=resp.status_code,
            text=resp.text,
        )
    except requests.RequestException as exc:
        result = FetchResult(
            url=url, final_url=None, status=None, text=None,
            error=f"{type(exc).__name__}: {exc}",
        )

    if cacheable:
        CACHE_DIR.mkdir(exist_ok=True)
        payload = {k: v for k, v in asdict(result).items() if k != "from_cache"}
        cache_file.write_text(json.dumps(payload), encoding="utf-8")
    return result


def _evaluate_robots(robots_text: str, url: str, user_agent: str = USER_AGENT) -> bool:
    """Pure evaluation of robots.txt rules for one URL (unit-testable offline)."""
    parser = RobotFileParser()
    parser.parse(robots_text.splitlines())
    return parser.can_fetch(user_agent, url)


def robots_allowed(url: str) -> bool | None:
    """Check the host's robots.txt before scraping.

    Returns True/False per the rules, or None when no robots.txt is
    reachable (conventionally treated as 'no restrictions', but we
    surface the difference to the caller/log).
    """
    parts = urlparse(url)
    result = fetch(f"{parts.scheme}://{parts.netloc}/robots.txt")
    if not result.ok or result.text is None:
        return None
    return _evaluate_robots(result.text, url)
