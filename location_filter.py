"""
Location filter for the target zone in La Plata.

The zone of interest (cocheras) is the rectangle centered at 39 y 6
(2 blocks in every direction), bounded by:
- Streets 37 to 41 (the 32-72 family)
- Streets 4 to 8 (the 1-31 family)
- Diagonals 107 and 108 (the short ones at Plaza Olazábal, 7 y 38) are inside

This module parses addresses and determines if they fall within these bounds.
It also uses La Plata's grid system to calculate cross streets from house numbers.

La Plata Grid System:
- Calles paralelas a Av. 1 (32-72): transversal = (centena * 2) + 32 (+33 después de calle 52)
- Calles paralelas a Av. 60 (1-31): transversal = (centena * 2) - 5
- Diagonales 73, 74, 79, 80: centena +/- según diagonal
- Diagonales 75, 76: centena + 14
- Diagonales 77, 78: centena + 1
"""

import re
import logging

logger = logging.getLogger(__name__)

# Zone of interest bounds: rectangle between streets 37-41 and 4-8 (center: 39 y 6)
ZONE_HIGH_MIN = 37  # streets in the 32-72 family
ZONE_HIGH_MAX = 41
ZONE_LOW_MIN = 4    # streets in the 1-31 family
ZONE_LOW_MAX = 8
# Short diagonals at Plaza Olazábal (7 y 38) - fully inside the zone
ZONE_DIAGONALS = {107, 108}
# Diagonals recognized during address parsing
VALID_DIAGONALS = {73, 74, 75, 76, 77, 78, 79, 80, 107, 108}

# Plaza Olazábal (7 y 38) borders the zone; every other known plaza is far from it
PLAZAS_IN = ['plaza olazábal', 'plaza olazabal']
PLAZAS_OUT = [
    'plaza rocha', 'plaza san martín', 'plaza san martin', 'plaza italia',
    'plaza paso', 'plaza moreno', 'plaza españa', 'plaza espana',
    'plaza matheu', 'plaza máximo paz', 'plaza maximo paz', 'plaza rivadavia',
    'parque saavedra', 'plaza malvinas', 'islas malvinas',
    'plaza güemes', 'plaza guemes', 'parque castelli', 'plaza belgrano',
]


def extract_street_and_house_number(address: str) -> list[tuple[int, int | None, str]]:
    """
    Extract street numbers and their associated house numbers from an address.

    Handles formats like:
    - "Calle 12 N° 728" -> [(12, 728, 'calle')]
    - "12 728" -> [(12, 728, 'calle')]
    - "Av. 44 N° 1234" -> [(44, 1234, 'avenida')]
    - "Diagonal 73 N° 1500" -> [(73, 1500, 'diagonal')]
    - "7 y 45" -> [(7, None, 'calle'), (45, None, 'calle')]
    - "45 e/ 7 y 8" -> [(45, None, 'calle'), (7, None, 'calle'), (8, None, 'calle')]

    Returns:
        list of tuples: (street_number, house_number or None, street_type)
    """
    if not address:
        return []

    addr_lower = address.lower()

    # Remove floor/apartment indicators that might confuse parsing
    addr_clean = addr_lower
    for word in ['piso', 'dto', 'depto', 'departamento', 'unidad', 'uf', 'pb', 'pa']:
        addr_clean = re.sub(rf'\b{word}\b\s*\d*', '', addr_clean)

    results = []

    # Pattern 1: "calle/av/diagonal X N° YYY" or "calle/av/diagonal X nro YYY"
    street_house_patterns = [
        (r'(?:calle|c\.?)\s*(\d{1,2})\s*(?:n[°º]?|nro\.?|numero)?\s*(\d{3,4})\b', 'calle'),
        (r'(?:avenida|av\.?)\s*(\d{1,2})\s*(?:n[°º]?|nro\.?|numero)?\s*(\d{3,4})\b', 'avenida'),
        (r'(?:diagonal|diag\.?)\s*(\d{1,3})\s*(?:n[°º]?|nro\.?|numero)?\s*(\d{3,4})\b', 'diagonal'),
    ]

    found_with_house = set()

    for pattern, street_type in street_house_patterns:
        matches = re.findall(pattern, addr_clean)
        for m in matches:
            try:
                street_num = int(m[0])
                house_num = int(m[1])
                if 1 <= street_num <= 200 and 100 <= house_num <= 9999:
                    results.append((street_num, house_num, street_type))
                    found_with_house.add(street_num)
            except (ValueError, IndexError):
                pass

    # Pattern 2: "Diagonal X Esq. Y NNN" (diagonal corner with house number)
    # "Diagonal 79 Esq. 55 1000" -> diagonal 79 with house 1000, cross street 55
    diagonal_corner_pattern = r'diagonal\s*(\d{1,3})\s*(?:esq\.?|esquina)\s*(\d{1,3})\s+(\d{3,4})\b'
    diagonal_corner_matches = re.findall(diagonal_corner_pattern, addr_clean)
    for m in diagonal_corner_matches:
        try:
            diag_num = int(m[0])
            cross_street = int(m[1])
            house_num = int(m[2])

            # Add diagonal with house number
            if diag_num in VALID_DIAGONALS and diag_num not in found_with_house:
                results.append((diag_num, house_num, 'diagonal'))
                found_with_house.add(diag_num)

            # Add cross street without house number
            if 1 <= cross_street <= 300 and cross_street not in found_with_house:
                results.append((cross_street, None, 'calle'))
                found_with_house.add(cross_street)
        except ValueError:
            pass

    # Pattern 3: "X Esq. Y NNN" (corner with house number, no diagonal prefix)
    # "7 Esq. 45 1000" -> street 7 with house 1000, cross street 45
    corner_pattern = r'\b(\d{1,3})\s*(?:esq\.?|esquina)\s*(\d{1,3})\s+(\d{3,4})\b'
    corner_matches = re.findall(corner_pattern, addr_clean)
    for m in corner_matches:
        try:
            main_street = int(m[0])
            cross_street = int(m[1])
            house_num = int(m[2])

            # Add main street with house number
            if 1 <= main_street <= 200 and main_street not in found_with_house:
                if main_street in VALID_DIAGONALS:
                    results.append((main_street, house_num, 'diagonal'))
                else:
                    results.append((main_street, house_num, 'calle'))
                found_with_house.add(main_street)

            # Add cross street without house number
            if 1 <= cross_street <= 300 and cross_street not in found_with_house:
                results.append((cross_street, None, 'calle'))
                found_with_house.add(cross_street)
        except ValueError:
            pass

    # Pattern 4: "X N°/n/nro YYY" where X is street and YYY is house number (without calle/av prefix)
    # "3 Nº 246", "60 N° 422", "7 n 1234"
    numero_pattern = r'\b(\d{1,3})\s*(?:n[°º]?|nro\.?)\s*(\d{3,4})\b'
    numero_matches = re.findall(numero_pattern, addr_clean)
    for m in numero_matches:
        try:
            street_num = int(m[0])
            house_num = int(m[1])
            if 1 <= street_num <= 200 and 100 <= house_num <= 9999 and street_num not in found_with_house:
                if street_num in VALID_DIAGONALS:
                    street_type = 'diagonal'
                else:
                    street_type = 'calle'
                results.append((street_num, house_num, street_type))
                found_with_house.add(street_num)
        except ValueError:
            pass

    # Pattern 5: "X YYY" where X is 1-2 digits and YYY is 3-4 digits (street + house number)
    # Only if we haven't already found this street with a house number
    # Use negative lookbehind to avoid matching "y 5 400" from "4 y 5 400"
    # Note: corner patterns (esq/esquina) are handled earlier, so those numbers are already in found_with_house
    simple_pattern = r'(?<!y\s)(?<!y)\b(\d{1,2})\s+(\d{3,4})\b'
    simple_matches = re.findall(simple_pattern, addr_clean)
    for m in simple_matches:
        try:
            street_num = int(m[0])
            house_num = int(m[1])
            if 1 <= street_num <= 80 and 100 <= house_num <= 9999 and street_num not in found_with_house:
                # Determine street type
                if street_num in VALID_DIAGONALS:
                    street_type = 'diagonal'
                else:
                    street_type = 'calle'  # All regular streets are "calles"
                results.append((street_num, house_num, street_type))
                found_with_house.add(street_num)
        except ValueError:
            pass

    # Pattern 4: Streets without house numbers (intersections like "7 y 45", "45 e/ 7 y 8")
    # Extract street numbers that weren't already found with house numbers
    street_only_patterns = [
        r'(?:calle|c\.?)\s*(\d{1,2})\b',
        r'(?:avenida|av\.?)\s*(\d{1,2})\b',
        r'(?:diagonal|diag\.?)\s*(\d{1,3})\b',
    ]

    for pattern in street_only_patterns:
        matches = re.findall(pattern, addr_clean)
        for m in matches:
            try:
                num = int(m)
                if 1 <= num <= 200 and num not in found_with_house:
                    if num in VALID_DIAGONALS:
                        results.append((num, None, 'diagonal'))
                    else:
                        results.append((num, None, 'calle'))
                    found_with_house.add(num)
            except ValueError:
                pass

    # Optional street-type word before a cross street ("11 e/ Avenida 38 y 39")
    tipo = r'(?:avenida|av\.?|calle|diagonal|diag\.?)?\s*'

    # Pattern 4: "X e/ Y y Z NNN" (street between two cross streets with optional house number)
    # "53 e/ 4 y 5 400" -> street 53, house 400, cross streets 4 and 5
    between_with_house_pattern = rf'\b(\d{{1,3}})\s*(?:e/|entre)\s*{tipo}(\d{{1,3}})\s*y\s*{tipo}(\d{{1,3}})\s+(\d{{3,4}})\b'
    between_house_matches = re.findall(between_with_house_pattern, addr_clean)
    for m in between_house_matches:
        try:
            main_street = int(m[0])
            cross1 = int(m[1])
            cross2 = int(m[2])
            house_num = int(m[3])

            # Add main street with house number
            if 1 <= main_street <= 200 and main_street not in found_with_house:
                if main_street in VALID_DIAGONALS:
                    results.append((main_street, house_num, 'diagonal'))
                else:
                    results.append((main_street, house_num, 'calle'))
                found_with_house.add(main_street)

            # Add cross streets without house number
            for cross in [cross1, cross2]:
                if 1 <= cross <= 300 and cross not in found_with_house:
                    if cross in VALID_DIAGONALS:
                        results.append((cross, None, 'diagonal'))
                    else:
                        results.append((cross, None, 'calle'))
                    found_with_house.add(cross)
        except ValueError:
            pass

    # Pattern 5: "X e/ Y y Z" or "X entre Y y Z" (street between two cross streets, no house number)
    between_pattern = rf'\b(\d{{1,3}})\s*(?:e/|entre)\s*{tipo}(\d{{1,3}})\s*y\s*{tipo}(\d{{1,3}})\b'
    between_matches = re.findall(between_pattern, addr_clean)
    for m in between_matches:
        for num_str in m:
            try:
                num = int(num_str)
                if 1 <= num <= 200 and num not in found_with_house:
                    if num in VALID_DIAGONALS:
                        results.append((num, None, 'diagonal'))
                    else:
                        results.append((num, None, 'calle'))
                    found_with_house.add(num)
            except ValueError:
                pass

    # Pattern 6: Standalone small numbers in intersection context (e.g., "7 y 45")
    # Upper bound 300 so out-of-casco streets (e.g. "41 y 115") are detected
    # as streets and rejected by the zone check instead of silently dropped.
    intersection_pattern = rf'\b(\d{{1,3}})\s*(?:y|e/|entre)\s*{tipo}(\d{{1,3}})\b'
    intersection_matches = re.findall(intersection_pattern, addr_clean)
    for m in intersection_matches:
        for num_str in m:
            try:
                num = int(num_str)
                if 1 <= num <= 300 and num not in found_with_house:
                    if num in VALID_DIAGONALS:
                        results.append((num, None, 'diagonal'))
                    else:
                        results.append((num, None, 'calle'))
                    found_with_house.add(num)
            except ValueError:
                pass

    return results


def calculate_cross_streets(street_num: int, house_num: int, street_type: str) -> tuple[int, int] | None:
    """
    Calculate cross streets from a house number using La Plata's grid system.

    La Plata formulas:
    - Calles paralelas a Av. 1 (32-72): (centena * 2) + 32 (o +33 después de calle 52)
    - Calles paralelas a Av. 60 (1-31): (centena * 2) - 5
    - Diagonales 73, 74, 79, 80: centena +/- según la diagonal
    - Diagonales 75, 76: centena + 14
    - Diagonales 77, 78: centena + 1

    Args:
        street_num: The main street number
        house_num: The house number
        street_type: 'calle' or 'diagonal'

    Returns:
        tuple (cross_street_1, cross_street_2) or None if can't calculate
    """
    if house_num < 100:
        return None

    centena = house_num // 100

    if street_type == 'diagonal':
        if street_num in {73, 74}:
            # Diagonal 73/74: van hacia el NE, cruzan calles bajas
            cross = centena + 1
            return (cross, cross + 1)
        elif street_num in {79, 80}:
            # Diagonal 79/80: van hacia el SE
            cross = centena + 1
            return (cross, cross + 1)
        elif street_num in {75, 76}:
            # Diagonal 75/76: centena + 14
            cross = centena + 14
            return (cross, cross + 1)
        elif street_num in {77, 78}:
            # Diagonal 77/78: centena + 1
            cross = centena + 1
            return (cross, cross + 1)
        else:
            return None

    elif street_num < 32:
        # Calles 1-31: cruzan calles 32-72
        # Fórmula: (centena * 2) + 32
        cross = (centena * 2) + 32
        return (cross, cross + 1)

    elif street_num >= 32:
        # Calles 32-72: cruzan calles 1-31
        # Fórmula: (centena * 2) - 5
        cross = (centena * 2) - 5
        if cross < 1:
            cross = 1
        return (cross, cross + 1)

    return None


def is_street_in_zone(street_num: int, street_type: str) -> bool:
    """
    Check if a street number is within the zone of interest.

    Args:
        street_num: The street number
        street_type: 'calle', 'avenida', or 'diagonal'

    Returns:
        True if in zone, False otherwise
    """
    if street_type == 'diagonal':
        return street_num in ZONE_DIAGONALS

    return (ZONE_LOW_MIN <= street_num <= ZONE_LOW_MAX) or \
           (ZONE_HIGH_MIN <= street_num <= ZONE_HIGH_MAX)


def extract_street_numbers(address: str) -> list[int]:
    """
    Extract street/avenue numbers from an address string (legacy function).

    Returns:
        list: List of street numbers found in the address
    """
    street_data = extract_street_and_house_number(address)
    return [s[0] for s in street_data]


def is_in_casco_urbano(address: str) -> bool | None:
    """
    Check if an address is within the target zone (38-41 / 5-7).

    This function:
    1. Checks for known areas outside the zone (other localidades)
    2. Extracts street numbers and house numbers
    3. Calculates cross streets from house numbers when possible
    4. Validates that ALL detected streets (main and cross) are in the zone

    Args:
        address: The address string to check

    Returns:
        True: Address is definitely inside the zone
        False: Address is definitely outside the zone
        None: Cannot determine (address unclear or no street numbers found)
    """
    if not address:
        return None

    addr_lower = address.lower()

    # Check for known areas outside casco urbano
    outside_areas = [
        'city bell', 'citybell', 'gonnet', 'gorina', 'hernandez', 'hernández',
        'villa elisa', 'ringuelet', 'tolosa', 'los hornos', 'san carlos',
        'altos de san lorenzo', 'villa elvira', 'melchor romero', 'abasto',
        'olmos', 'etcheverry', 'arturo segui', 'arturo seguí'
    ]

    for area in outside_areas:
        if area in addr_lower:
            logger.debug(f"Address '{address}' is in '{area}' - outside target zone")
            return False

    # Extract street numbers with house numbers
    street_data = extract_street_and_house_number(address)

    if not street_data:
        logger.debug(f"No street numbers found in '{address}'")
        return None

    logger.debug(f"Found street data {street_data} in '{address}'")

    # Collect all streets to validate (main streets + calculated cross streets)
    all_streets = []

    for street_num, house_num, street_type in street_data:
        # Add main street
        all_streets.append((street_num, street_type))

        # Calculate and add cross streets if we have a house number
        if house_num is not None:
            cross = calculate_cross_streets(street_num, house_num, street_type)
            if cross:
                cross1, cross2 = cross
                # Cross streets are always 'calle' (all streets in La Plata are calles)
                all_streets.append((cross1, 'calle'))
                all_streets.append((cross2, 'calle'))
                logger.debug(f"Calculated cross streets for calle {street_num} N° {house_num}: {cross1}-{cross2}")

    # Validate all streets
    valid_count = 0
    invalid_streets = []

    for street_num, street_type in all_streets:
        if is_street_in_zone(street_num, street_type):
            valid_count += 1
        else:
            invalid_streets.append((street_num, street_type))

    if invalid_streets:
        logger.debug(f"Streets outside zone: {invalid_streets}")
        return False

    if valid_count > 0:
        logger.debug(f"Address appears to be in target zone: {all_streets}")
        return True

    return None


def plaza_verdict(text: str) -> str | None:
    """Return 'in'/'out' if the text mentions a known plaza, else None."""
    t = text.lower()
    for p in PLAZAS_IN:
        if p in t:
            return 'in'
    for p in PLAZAS_OUT:
        if p in t:
            return 'out'
    return None


def zone_verdict(address: str) -> str:
    """
    Classify an address relative to the target zone: 'in', 'out' or 'unknown'.

    Stricter than is_in_casco_urbano: 'in' requires streets from BOTH grid
    families (e.g. "40 e/ 5 y 6"). Streets from a single family ("38 y 39")
    cannot pin down the block along the street, so they stay 'unknown'.
    Falls back to known plaza references when streets are inconclusive.
    """
    if not address:
        return 'unknown'

    result = is_in_casco_urbano(address)
    if result is False:
        return 'out'

    if result is True:
        families = set()
        for street_num, house_num, street_type in extract_street_and_house_number(address):
            if street_type == 'diagonal':
                if street_num in ZONE_DIAGONALS:
                    # Short plaza diagonals lie fully inside the zone - conclusive
                    families.update(('high', 'low'))
                continue
            families.add('high' if street_num >= 32 else 'low')
            if house_num is not None:
                cross = calculate_cross_streets(street_num, house_num, street_type)
                if cross:
                    families.add('high' if cross[0] >= 32 else 'low')
        if len(families) == 2:
            return 'in'

    return plaza_verdict(address) or 'unknown'


def filter_by_location(listing: dict, include_unknown: bool = False) -> bool:
    """
    Filter a listing by location.

    Args:
        listing: The listing dictionary (must have 'address' key)
        include_unknown: If True, include listings where location can't be determined

    Returns:
        True if listing should be included, False otherwise
    """
    verdict = zone_verdict(listing.get('address', ''))

    if verdict == 'unknown':
        return include_unknown

    return verdict == 'in'
