"""Pipeline CLI.

    python -m src.main scrape
    python -m src.main identify
    python -m src.main resolve [--limit N] [--no-search]
    python -m src.main all

Each stage reads/writes the same JSON file under output/results.json, so stages
can be re-run and inspected independently.
"""
from __future__ import annotations

import argparse

from . import identifier, resolver, scraper


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="cronos-referenzen")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("scrape", help="stage 1: fetch page, extract logo imgs")

    sub.add_parser("identify", help="stage 2: filenames -> candidate names")

    r = sub.add_parser("resolve", help="stage 3: names -> verified domains")
    r.add_argument("--limit", type=int, help="only resolve the first N (for iterating)")
    r.add_argument("--no-search", action="store_true",
                   help="skip web search, use pattern guesses only")

    a = sub.add_parser("all", help="run the full pipeline")
    a.add_argument("--limit", type=int)
    a.add_argument("--no-search", action="store_true")
    return p


def main() -> None:
    args = build_parser().parse_args()
    if args.cmd in ("scrape", "all"):
        scraper.run()
    if args.cmd in ("identify", "all"):
        identifier.run()
    if args.cmd in ("resolve", "all"):
        resolver.run(limit=args.limit, use_search=not args.no_search)


if __name__ == "__main__":
    main()
