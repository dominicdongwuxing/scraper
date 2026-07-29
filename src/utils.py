"""Shared helpers."""
from __future__ import annotations

import json
from pathlib import Path

from .constants import RESULTS_PATH


def load_results(path: Path | str = RESULTS_PATH) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save_results(payload: dict, path: Path | str = RESULTS_PATH) -> Path:
    out = Path(path)
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return out
