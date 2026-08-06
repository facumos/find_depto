import re
import logging
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from .browser_manager import create_context, run_in_browser_thread

logger = logging.getLogger(__name__)

BASE_URL = "https://www.zonaprop.com.ar"
# Order by most recent (orden-publicado-descendente) to get newest listings first
SEARCH_BASE = "https://www.zonaprop.com.ar/cocheras-alquiler-la-plata-orden-publicado-descendente"


def parse_price(text):
    """Parse price from text like '$ 450.000'"""
    # Remove USD prices, keep ARS only
    if "USD" in text.upper() or "U$S" in text.upper():
        return None
    text = text.replace("$", "").replace(".", "").replace(" ", "").strip()
    try:
        return int(re.sub(r'[^\d]', '', text))
    except ValueError:
        return None


def parse_expensas(text):
    """Parse expensas from text like '$ 50.000 Expensas'"""
    match = re.search(r'\$?\s*([\d\.]+)\s*expensas', text.lower())
    if match:
        try:
            return int(match.group(1).replace(".", ""))
        except ValueError:
            pass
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


def parse_listing_from_text(card_text, url):
    """Parse listing data from card text content."""
    lines = card_text.strip().split('\n')

    price = None
    expensas = None
    rooms = None
    address = None
    m2 = None

    for line in lines:
        line = line.strip()

        # Parse price (usually starts with $)
        if line.startswith('$') and price is None:
            if 'expensas' not in line.lower():
                price = parse_price(line)

        # Parse expensas
        if 'expensas' in line.lower() and expensas is None:
            expensas = parse_expensas(line)

        # Parse rooms
        if 'amb' in line.lower() and rooms is None:
            rooms = parse_rooms(line)

        # Parse m2
        if m2 is None and ('m²' in line or 'm2' in line.lower() or 'mts' in line.lower()):
            m2 = parse_m2(line)

        # Parse address - try to extract street pattern from each line
        if address is None and line and not line.startswith('$'):
            extracted = extract_address(line)
            if extracted:
                address = extracted
            # Fallback: check for "La Plata" mention
            elif 'la plata' in line.lower():
                address = line

    # If address not found line by line, try full text
    if not address:
        address = extract_address(card_text)

    # If m2 not found line by line, try full text
    if m2 is None:
        m2 = parse_m2(card_text)

    return price, expensas, rooms, address, m2


def _scrape_zonaprop_sync(max_pages, delay):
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
            url = f"{SEARCH_BASE}.html" if page_num == 1 else f"{SEARCH_BASE}-pagina-{page_num}.html"
            logger.debug(f"Scraping ZonaProp page {page_num}: {url}")

            try:
                page.goto(url, wait_until="domcontentloaded", timeout=30000)
                page.wait_for_timeout(delay * 1000)

                # Wait for listings to load
                page.wait_for_selector('div[data-posting-type]', timeout=15000)

                # Get all listing cards
                cards = page.query_selector_all('div[data-posting-type]')

                if not cards:
                    logger.info(f"No ZonaProp listings found on page {page_num}, stopping")
                    break

                logger.debug(f"Found {len(cards)} ZonaProp listings on page {page_num}")

                for card in cards:
                    try:
                        # Get link
                        link_elem = card.query_selector('a[href*="/propiedades/"]') or card.query_selector('a')
                        if not link_elem:
                            continue

                        href = link_elem.get_attribute("href")
                        if not href:
                            continue

                        full_url = BASE_URL + href if href.startswith("/") else href

                        # Extract ID from URL (e.g., "58127503" from "...58127503.html")
                        id_match = re.search(r'(\d{6,})\.html', full_url)
                        if id_match:
                            listing_id = id_match.group(1)
                        else:
                            logger.warning(f"Could not extract ID from ZonaProp URL: {full_url}")
                            continue  # Skip listings without valid ID

                        # Parse from card text
                        card_text = card.inner_text()
                        price, expensas, rooms, address, m2 = parse_listing_from_text(card_text, full_url)

                        if price is None:
                            continue

                        listing = {
                            "id": f"zonaprop_{listing_id}",
                            "price": price,
                            "rooms": rooms,
                            "expensas": expensas,
                            "m2": m2,
                            "address": address or "",
                            "url": full_url,
                            "source": "zonaprop"
                        }

                        listings.append(listing)

                    except Exception as e:
                        logger.warning(f"Error parsing ZonaProp card: {e}")
                        continue

            except PlaywrightTimeout:
                logger.warning(f"Timeout on ZonaProp page {page_num}")
                break
            except Exception as e:
                logger.error(f"Error on ZonaProp page {page_num}: {e}")
                break

    except Exception as e:
        logger.error(f"Failed to initialize Playwright for ZonaProp: {e}")
    finally:
        # Always close the context (but not the browser - it's shared)
        if context:
            try:
                context.close()
            except:
                pass

    logger.info(f"Successfully scraped {len(listings)} listings from ZonaProp")
    return listings


def scrape_zonaprop(max_pages=1, delay=3):
    """
    Scrape apartment listings from ZonaProp using Playwright.
    Runs in a separate thread to avoid asyncio conflicts.

    Args:
        max_pages: Maximum number of pages to scrape
        delay: Delay between actions in seconds

    Returns:
        list: List of apartment listing dictionaries
    """
    return run_in_browser_thread(_scrape_zonaprop_sync, max_pages, delay)
