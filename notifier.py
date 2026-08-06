import requests
import logging
import time
from location_filter import extract_street_and_house_number, calculate_cross_streets

logger = logging.getLogger(__name__)


def format_address(address: str) -> str:
    """
    Format address to show main street and cross streets.
    Returns formatted string like "6 e/ 39 y 40" or empty string if can't parse.
    """
    if not address:
        return ""

    street_data = extract_street_and_house_number(address)
    if not street_data:
        return ""

    # Find a street with house number to calculate cross streets
    for street_num, house_num, street_type in street_data:
        if house_num is not None:
            cross = calculate_cross_streets(street_num, house_num, street_type)
            if cross:
                cross1, cross2 = cross
                return f"{street_num} e/ {cross1} y {cross2}"

    # If no house number, try to build from intersection data (e.g., "6 e/ 39 y 40")
    if len(street_data) >= 3:
        # Assume first is main street, next two are cross streets
        main = street_data[0][0]
        cross1 = street_data[1][0]
        cross2 = street_data[2][0]
        return f"{main} e/ {cross1} y {cross2}"
    elif len(street_data) == 2:
        # Just two streets, show as intersection
        s1 = street_data[0][0]
        s2 = street_data[1][0]
        return f"{s1} y {s2}"
    elif len(street_data) == 1:
        return f"Calle {street_data[0][0]}"

    return ""

def format_number(value):
    """Format number with thousands separator (dot for Argentina)."""
    if value is None or value == 'N/A':
        return 'N/A'
    try:
        return f"{int(value):,}".replace(",", ".")
    except (ValueError, TypeError):
        return str(value)


def send_message(token, chat_id, ap, max_retries=3, retry_delay=2):
    """
    Send a message to Telegram with retry logic.

    Args:
        token: Telegram bot token
        chat_id: Chat ID to send message to
        ap: Apartment listing dictionary
        max_retries: Maximum number of retry attempts
        retry_delay: Delay between retries in seconds

    Raises:
        Exception: If message sending fails after all retries
    """
    price = format_number(ap.get('price'))
    expensas = format_number(ap.get('expensas'))
    m2 = ap.get('m2')
    m2_str = f"{m2} m²" if m2 else "N/A"

    # Format address
    address = ap.get('address', '')
    formatted_addr = format_address(address)
    address_line = f"📍 {formatted_addr}\n" if formatted_addr else ""

    text = (
        f"🚗 <b>Nueva cochera en alquiler (La Plata)</b>\n\n"
        f"💲 Alquiler: ${price}\n"
        f"🧾 Expensas: ${expensas}\n"
        f"📐 {m2_str}\n"
        f"{address_line}\n"
        f"🔗 {ap.get('url', '#')}"
    )

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML"
    }
    
    for attempt in range(max_retries):
        try:
            response = requests.post(url, json=payload, timeout=10)
            response.raise_for_status()
            
            result = response.json()
            if not result.get("ok"):
                error_msg = result.get("description", "Unknown error")
                raise Exception(f"Telegram API error: {error_msg}")
            
            return result
            
        except requests.exceptions.RequestException as e:
            if attempt == max_retries - 1:
                logger.error(f"Failed to send message after {max_retries} attempts: {e}")
                raise
            
            logger.warning(f"Attempt {attempt + 1} failed, retrying in {retry_delay}s: {e}")
            time.sleep(retry_delay)
