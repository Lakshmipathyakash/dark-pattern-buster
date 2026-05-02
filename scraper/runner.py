"""
Scraping orchestrator.

Flow per site per query:
  1. Open search results page
  2. Collect product page URLs
  3. Visit each product page, extract data
  4. Save to raw store
"""

import time
import random
import logging
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, WebDriverException

from scraper.driver import get_driver
from scraper.extractor import extract_product_data
from scraper.targets import TARGETS, SEARCH_QUERIES
from storage.raw_store import save_raw, get_raw_stats
from config.settings import REQUEST_DELAY_MIN, REQUEST_DELAY_MAX, SELENIUM_TIMEOUT, MAX_RETRIES

log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _polite_delay():
    time.sleep(random.uniform(REQUEST_DELAY_MIN, REQUEST_DELAY_MAX))


def _get_product_links(driver, site: str, query: str, max_links: int) -> list[str]:
    """Navigate to search page and collect product URLs."""
    config     = TARGETS[site]
    search_url = config["search_url"].format(query=query.replace(" ", "+"))

    try:
        driver.get(search_url)
        WebDriverWait(driver, SELENIUM_TIMEOUT).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, config["product_cards"]))
        )
        _polite_delay()

        links = []
        for selector in config["product_links"].split(", "):
            els = driver.find_elements(By.CSS_SELECTOR, selector.strip())
            for el in els:
                href = el.get_attribute("href")
                if href and href.startswith("http") and href not in links:
                    links.append(href)
                if len(links) >= max_links:
                    break

        log.info(f"    Found {len(links)} links for '{query}' on {site}")
        return links[:max_links]

    except TimeoutException:
        log.warning(f"    Timeout loading search page for '{query}' on {site}")
        return []


def _scrape_page(driver, url: str, site: str) -> dict | None:
    """
    Fetch one product page with retry logic.
    Returns extracted dict or None on failure.
    """
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            driver.get(url)
            WebDriverWait(driver, SELENIUM_TIMEOUT).until(
                EC.presence_of_element_located((By.TAG_NAME, "body"))
            )
            _polite_delay()

            data = extract_product_data(driver.page_source, site, url)

            if data.get("title"):
                return data
            else:
                log.debug(f"    No title found (attempt {attempt}): {url[:70]}")

        except TimeoutException:
            log.warning(f"    Timeout (attempt {attempt}): {url[:70]}")
        except WebDriverException as e:
            log.error(f"    WebDriver error (attempt {attempt}): {e}")

        if attempt < MAX_RETRIES:
            time.sleep(3)

    return None


# ---------------------------------------------------------------------------
# Public runner
# ---------------------------------------------------------------------------

def run_scraper(
    sites: list[str]       = None,
    queries: list[str]     = None,
    max_products_per_query: int = 5,
    headless: bool         = True,
) -> dict:
    """
    Entry point. Scrapes listed sites × queries, saves to raw store.
    Returns a summary dict.
    """
    sites   = sites   or ["flipkart"]
    queries = queries or SEARCH_QUERIES[:3]

    saved  = 0
    failed = 0

    driver = get_driver(headless=headless)

    try:
        for site in sites:
            log.info(f"Site: {site}")
            for query in queries:
                log.info(f"  Query: '{query}'")
                links = _get_product_links(driver, site, query, max_products_per_query)

                for i, url in enumerate(links, start=1):
                    log.info(f"  [{i}/{len(links)}] {url[:80]}")
                    data = _scrape_page(driver, url, site)

                    if data:
                        path = save_raw(data)
                        log.info(f"    Saved → {path}")
                        saved += 1
                    else:
                        log.warning(f"    Skipped (extraction failed)")
                        failed += 1

    finally:
        driver.quit()

    stats = get_raw_stats()
    log.info(f"\nRun complete — saved: {saved} | failed: {failed}")
    log.info(f"Store: {stats}")

    return {"saved": saved, "failed": failed, "store": stats}
