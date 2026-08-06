"""
Resolve ambiguous listing addresses before filtering.

Listing cards often carry incomplete addresses ("La Plata, La Plata",
"38 y 119" truncated to "38 y 39", etc.). For listings whose zone can't be
determined from the card address, this module tries, in order:

1. The URL slug (often encodes the address, e.g. "...-av-13-entre-63-y-64-...")
2. The listing's detail page (address header + title + description)

Listings that remain 'unknown' after this are dropped by the location filter.
MercadoLibre detail pages sit behind a login wall, so they are skipped.
"""

import re
import logging

import requests
from bs4 import BeautifulSoup

from location_filter import zone_verdict
from scrappers.zonaprop import extract_address

logger = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}


def slug_text(url: str) -> str:
    """Turn a listing URL slug into address-like text."""
    slug = url.split('/')[-1].split('?')[0]
    slug = re.sub(r'\.html.*$', '', slug)
    slug = re.sub(r'\d{5,}', ' ', slug)  # drop listing ids
    return slug.replace('-', ' ')


def _candidate(text: str) -> str | None:
    """Return an address with a conclusive zone verdict extracted from text, or None."""
    if not text:
        return None
    for cand in (extract_address(text), text):
        if cand and zone_verdict(cand) != 'unknown':
            return cand
    return None


def _resolve_requests_detail(ap: dict, address_selector: str) -> bool:
    """
    Fetch a detail page with requests and try to extract a usable address.
    Returns False if the page could not be fetched at all.
    """
    try:
        r = requests.get(ap['url'], headers=HEADERS, timeout=15)
        r.raise_for_status()
    except requests.RequestException as e:
        logger.warning(f"Could not fetch detail page for {ap['id']}: {e}")
        return False

    soup = BeautifulSoup(r.text, 'html.parser')

    parts = []
    elem = soup.select_one(address_selector)
    if elem:
        addr = elem.get_text(' ', strip=True)
        # A bare number in the address header means the street ("47")
        if re.fullmatch(r'\d{1,3}', addr):
            addr = f"calle {addr}"
        parts.append(addr)
    if soup.title:
        parts.append(soup.title.get_text(strip=True))
    desc = soup.select_one('#description, [class*="description"]')
    if desc:
        parts.append(desc.get_text(' ', strip=True)[:500])

    _apply_candidate(ap, parts)
    return True


def _resolve_zonaprop_details(aps: list) -> list:
    """
    Fetch ZonaProp detail pages with Playwright (Cloudflare-protected).
    Returns the listings whose page could not be read (challenge/error).
    """
    from scrappers.browser_manager import create_context, run_in_browser_thread

    def worker(aps):
        failed = []
        context = None
        try:
            context = create_context()
            page = context.new_page()
            for i, ap in enumerate(aps):
                try:
                    if i > 0:
                        page.wait_for_timeout(2500)  # don't hammer Cloudflare

                    challenged = True
                    for _ in range(2):
                        page.goto(ap['url'], wait_until='domcontentloaded', timeout=30000)
                        page.wait_for_timeout(3000)
                        # Give the Cloudflare challenge a chance to clear itself
                        for _ in range(8):
                            if 'just a moment' not in page.title().lower():
                                break
                            page.wait_for_timeout(2000)
                        if 'just a moment' not in page.title().lower():
                            challenged = False
                            break
                        page.wait_for_timeout(4000)

                    if challenged:
                        logger.warning(f"Cloudflare challenge not cleared for {ap['id']}")
                        failed.append(ap)
                        continue

                    parts = []
                    for sel in ('h1', '.section-location-property',
                                '#longDescription', '[class*="description"]'):
                        elem = page.query_selector(sel)
                        if elem:
                            parts.append(elem.inner_text().strip()[:500])
                    _apply_candidate(ap, parts)
                except Exception as e:
                    logger.warning(f"Detail fetch failed for {ap['id']}: {e}")
                    failed.append(ap)
        finally:
            if context:
                try:
                    context.close()
                except Exception:
                    pass
        return failed

    return run_in_browser_thread(worker, aps)


def _apply_candidate(ap: dict, parts: list) -> None:
    for text in parts:
        cand = _candidate(text)
        if cand:
            logger.info(f"Resolved address from detail page: {ap['id']} -> '{cand[:60]}'")
            ap['address'] = cand[:120]
            return
    logger.info(f"Address still unknown after detail page: {ap['id']}")


def resolve_addresses(listings: list) -> list:
    """
    Improve addresses of listings whose zone is inconclusive. Mutates in place.

    Returns the listings whose detail page could not be READ (challenge or
    network error) - the caller may retry those in a later run. Listings whose
    page was read but contained no usable address are not returned.
    """
    pending = [ap for ap in listings if zone_verdict(ap.get('address', '')) == 'unknown']
    if not pending:
        return []

    logger.info(f"Resolving addresses for {len(pending)} listings with unknown zone")

    # Step 1: URL slug (free)
    still_pending = []
    for ap in pending:
        cand = _candidate(slug_text(ap['url']))
        if cand:
            logger.info(f"Resolved address from URL slug: {ap['id']} -> '{cand[:60]}'")
            ap['address'] = cand[:120]
        else:
            still_pending.append(ap)

    # Step 2: detail pages, per source
    by_source = {}
    for ap in still_pending:
        by_source.setdefault(ap.get('source', ''), []).append(ap)

    failed = []
    for ap in by_source.get('argenprop', []):
        if not _resolve_requests_detail(ap, 'h2.titlebar__address'):
            failed.append(ap)
    for ap in by_source.get('inmobusqueda', []):
        if not _resolve_requests_detail(ap, 'h1'):
            failed.append(ap)

    zonaprop_pending = by_source.get('zonaprop', [])
    if zonaprop_pending:
        failed.extend(_resolve_zonaprop_details(zonaprop_pending))

    # mercadolibre: detail pages require login - nothing we can do
    return failed
