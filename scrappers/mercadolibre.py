import re
import logging
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from .browser_manager import create_context, run_in_browser_thread

logger = logging.getLogger(__name__)

BASE_URL = "https://inmuebles.mercadolibre.com.ar"
# Order by most recent (_OrderId_BEGINS*DESC) to get newest listings first
# Use "bsas-gba-sur/la-plata" to exclude "mar-del-plata"
SEARCH_BASE = "https://inmuebles.mercadolibre.com.ar/cocheras/alquiler/bsas-gba-sur/la-plata_OrderId_BEGINS*DESC"

def parse_price(text):
    """Parse price from text like '$ 450.000' or '450000'. Returns None for USD prices."""
    # Skip USD prices
    if "USD" in text.upper() or "U$S" in text.upper() or "US$" in text.upper():
        return None
    text = re.sub(r'[^\d]', '', text)
    try:
        return int(text) if text else None
    except ValueError:
        return None


def parse_rooms(text):
    """
    Parse number of rooms from text.
    Looks for patterns like '2 amb', '3 ambientes', '2 dorm', '1 dormitorio'

    Since listings may show dormitorios (bedrooms), we convert:
    - 1 dorm = 2 ambientes (1 bedroom + living)
    - 2 dorm = 3 ambientes (2 bedrooms + living)
    """
    # First try 'ambientes' or 'amb'
    match = re.search(r'(\d+)\s*amb', text.lower())
    if match:
        return int(match.group(1))

    # Try dormitorios/dorm (bedrooms)
    match = re.search(r'(\d+)\s*dorm', text.lower())
    if match:
        bedrooms = int(match.group(1))
        # Convert bedrooms to ambientes: bedrooms + 1 (for living room)
        return bedrooms + 1

    return None


def parse_expensas(text):
    """Try to find expensas in text"""
    match = re.search(r'expensas[:\s]*\$?\s*([\d\.]+)', text.lower())
    if match:
        try:
            return int(match.group(1).replace(".", ""))
        except ValueError:
            pass
    return None


def parse_m2(text):
    """
    Parse surface area (m2) from text.
    Looks for patterns like '45 m²', '45m2', '45 m2', '45 mts'
    """
    patterns = [
        r'(\d+)\s*m[²2]',           # 45 m², 45m2, 45 m2
        r'(\d+)\s*mts?\.?(?:\s|$)',  # 45 mts, 45 mt
        r'(\d+)\s*metros?',          # 45 metros
    ]

    for pattern in patterns:
        match = re.search(pattern, text.lower())
        if match:
            try:
                m2 = int(match.group(1))
                if 10 <= m2 <= 500:
                    return m2
            except ValueError:
                pass

    return None


def extract_address(text):
    """
    Extract address from listing text.

    Handles La Plata style addresses like:
    - "60 n422" -> "60 n422"
    - "3 Nº 246 E/ 36 y 37" -> "3 Nº 246 E/ 36 y 37"
    - "40 e/ 14 y 15" -> "40 e/ 14 y 15"
    """
    if not text:
        return ""

    # Normalize common variations
    normalized = text.replace('°', '°').replace('º', '°').replace('Nº', 'N°').replace('nº', 'n°')

    # Patterns ordered from most specific to least specific
    patterns = [
        # Street with entre calles + door number at end
        # "53 e/ 4 y 5 400", "60 entre 4 y 5 1234"
        r'(\d{1,3}\s*(?:e/|entre)\s*\d{1,3}\s*y\s*\d{1,3}\s+\d{3,4})',

        # Full address with entre calles (requires N°/N/n indicator): "3 Nº 246 E/ 36 y 37"
        r'(\d{1,3}\s*(?:N°|n°|N|n|Nro\.?|nro\.?)\s*\d{1,4}\s*(?:e/|entre)\s*\d{1,3}\s*y\s*\d{1,3})',

        # Street with door number: "60 n422", "60 N° 422", "calle 7 N° 123"
        r'((?:calle\s*)?\d{1,3}\s*(?:N°|n°|N|n|Nro\.?|nro\.?)\s*\d{1,4})',

        # Street slash format: "60/ 4 y 5"
        r'(\d{1,3}\s*/\s*\d{1,3}\s*y\s*\d{1,3})',

        # Street with entre calles: "40 e/ 14 y 15"
        r'(\d{1,3}\s*(?:e/|entre)\s*\d{1,3}\s*y\s*\d{1,3})',

        # Two streets intersection: "7 y 45"
        r'(\d{1,3}\s+y\s+\d{1,3})',

        # Calle or Avenida with number
        r'((?:calle|av\.?|avenida)\s*\d{1,3}[^,\n]{0,30})',

        # Diagonal streets
        r'(diagonal\s*\d{1,3}[^,\n]{0,30})',
    ]

    for pattern in patterns:
        match = re.search(pattern, normalized, re.I)
        if match:
            result = match.group(1).strip()
            result = re.sub(r'\s+', ' ', result)
            return result[:80]

    return ""


def _scrape_mercadolibre_sync(max_pages, delay):
    """
    Internal sync function that runs in the Playwright thread.
    """
    listings = []
    context = None

    try:
        # Use shared browser instance
        context = create_context()
        page = context.new_page()

        for page_num in range(1, max_pages + 1):
            offset = (page_num - 1) * 48
            url = SEARCH_BASE if page_num == 1 else f"{SEARCH_BASE}_Desde_{offset + 1}"
            logger.debug(f"Scraping MercadoLibre page {page_num}: {url}")

            try:
                page.goto(url, wait_until="networkidle", timeout=30000)
                page.wait_for_timeout(delay * 1000)

                # Wait for listings to load - try multiple selectors
                try:
                    page.wait_for_selector('li.ui-search-layout__item, .poly-card, .ui-search-result', timeout=10000)
                except PlaywrightTimeout:
                    logger.info(f"No MercadoLibre listings found on page {page_num}")
                    break

                # Get all listing cards - try multiple selectors
                cards = page.query_selector_all('li.ui-search-layout__item')
                if not cards:
                    cards = page.query_selector_all('.poly-card')
                if not cards:
                    cards = page.query_selector_all('.ui-search-result')

                if not cards:
                    logger.info(f"No MercadoLibre listings found on page {page_num}, stopping")
                    break

                logger.debug(f"Found {len(cards)} MercadoLibre listings on page {page_num}")

                for card in cards:
                    try:
                        # Get link
                        link_elem = card.query_selector('a[href*="cochera"]') or card.query_selector('a')
                        if not link_elem:
                            continue

                        full_url = link_elem.get_attribute("href")
                        if not full_url or "mercadolibre" not in full_url:
                            continue

                        # Extract MLA ID for deduplication (URL contains tracking params that change)
                        mla_match = re.search(r'(MLA-?\d+)', full_url)
                        if mla_match:
                            listing_id = mla_match.group(1)
                        else:
                            logger.warning(f"Could not extract MLA ID from: {full_url}")
                            continue  # Skip listings without valid ID

                        # Get price - try multiple selectors
                        price_elem = card.query_selector('.andes-money-amount__fraction')
                        if not price_elem:
                            price_elem = card.query_selector('[class*="price"]')

                        if not price_elem:
                            continue

                        price = parse_price(price_elem.inner_text())
                        if price is None:
                            continue

                        # Get rooms and m2 from card text
                        card_text = card.inner_text()
                        rooms = parse_rooms(card_text)

                        # Get expensas (usually not in card, but try)
                        expensas = parse_expensas(card_text)

                        # Get m2
                        m2 = parse_m2(card_text)

                        # Get address/location
                        address = ""
                        location_elem = card.query_selector('.poly-component__location, .ui-search-item__location, [class*="location"]')
                        if location_elem:
                            address = location_elem.inner_text().strip()

                        # If no address from selector or address looks incomplete, try extraction
                        if not address or len(address) < 5:
                            address = extract_address(card_text)
                        elif not re.search(r'\d{1,3}\s*(?:y|/|e/|entre|N°|n°)', address):
                            # Address doesn't have typical La Plata street pattern, try extraction
                            extracted = extract_address(card_text)
                            if extracted:
                                address = extracted

                        # Fallback: try line by line
                        if not address:
                            for line in card_text.split('\n'):
                                line = line.strip()
                                extracted = extract_address(line)
                                if extracted:
                                    address = extracted
                                    break
                                elif 'la plata' in line.lower():
                                    address = line
                                    break

                        listing = {
                            "id": f"mercadolibre_{listing_id}",
                            "price": price,
                            "rooms": rooms,
                            "expensas": expensas,
                            "m2": m2,
                            "address": address,
                            "url": full_url,
                            "source": "mercadolibre"
                        }

                        listings.append(listing)

                    except Exception as e:
                        logger.warning(f"Error parsing MercadoLibre card: {e}")
                        continue

            except PlaywrightTimeout:
                logger.warning(f"Timeout on MercadoLibre page {page_num}")
                break
            except Exception as e:
                logger.error(f"Error on MercadoLibre page {page_num}: {e}")
                break

    except Exception as e:
        logger.error(f"Failed to initialize Playwright for MercadoLibre: {e}")
    finally:
        # Always close the context (but not the browser - it's shared)
        if context:
            try:
                context.close()
            except:
                pass

    logger.info(f"Successfully scraped {len(listings)} listings from MercadoLibre")
    return listings


def scrape_mercadolibre(max_pages=1, delay=2):
    """
    Scrape apartment listings from MercadoLibre Inmuebles using Playwright.
    Runs in a separate thread to avoid asyncio conflicts.

    Args:
        max_pages: Maximum number of pages to scrape
        delay: Delay between actions in seconds

    Returns:
        list: List of apartment listing dictionaries
    """
    return run_in_browser_thread(_scrape_mercadolibre_sync, max_pages, delay)
