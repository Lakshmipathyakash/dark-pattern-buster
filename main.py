"""
Dark Pattern Buster — CLI entry point.

Usage examples:
  python main.py                                        # defaults: flipkart, 3 queries, 5 products each
  python main.py --sites flipkart amazon               # both sites
  python main.py --queries "laptop" "phone"            # custom queries
  python main.py --max-products 10                     # scrape more per query
  python main.py --no-headless                         # watch the browser (debug)
  python main.py --stats                               # show raw store summary
"""

import argparse
import logging

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)


def main():
    parser = argparse.ArgumentParser(
        description="Dark Pattern Buster — Phase 1 Scraper"
    )
    parser.add_argument(
        "--sites", nargs="+", default=["flipkart"],
        choices=["flipkart", "amazon"],
        help="Sites to scrape (default: flipkart)",
    )
    parser.add_argument(
        "--queries", nargs="+", default=None,
        help="Search queries (default: first 3 from targets.py)",
    )
    parser.add_argument(
        "--max-products", type=int, default=5, metavar="N",
        help="Max product pages to scrape per query (default: 5)",
    )
    parser.add_argument(
        "--no-headless", action="store_true",
        help="Show the browser window (useful for debugging)",
    )
    parser.add_argument(
        "--stats", action="store_true",
        help="Print raw store stats and exit",
    )

    args = parser.parse_args()

    if args.stats:
        from storage.raw_store import get_raw_stats
        import json
        print(json.dumps(get_raw_stats(), indent=2))
        return

    from scraper.runner import run_scraper
    run_scraper(
        sites=args.sites,
        queries=args.queries,
        max_products_per_query=args.max_products,
        headless=not args.no_headless,
    )


if __name__ == "__main__":
    main()
