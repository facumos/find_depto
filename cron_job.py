#!/usr/bin/env python3
"""
Cron job script for apartment notifications.
Designed to run hourly via Railway Cron, GitHub Actions, or system cron.

This script:
1. Scrapes all apartment sources
2. Filters for new apartments matching criteria
3. Sends Telegram notifications
4. Exits (no persistent process)

Usage:
    python cron_job.py
"""

import os
import sys
import gc
import logging
from datetime import datetime
from dotenv import load_dotenv

# Change to script directory for relative imports
os.chdir(os.path.dirname(os.path.abspath(__file__)))

load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('cron_job.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# Import after changing directory
from scrappers.argenprop import scrape_argenprop
from scrappers.zonaprop import scrape_zonaprop
from scrappers.mercadolibre import scrape_mercadolibre
from scrappers.inmobusqueda import scrape_inmobusqueda
from scrappers.browser_manager import close_browser
from filters import matches
from address_resolver import resolve_addresses
from storage import load_sent, save_sent, load_queue, save_queue
from user_config import get_all_user_ids, get_user_config
from notifier import send_message

# Configuration
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
MAX_LISTINGS_PER_SOURCE = 2

# Quiet hours - don't send notifications between these hours (0-23)
QUIET_HOURS_START = 0   # midnight
QUIET_HOURS_END = 8     # 8 AM


def is_quiet_hours():
    """Check if current time is within quiet hours."""
    current_hour = datetime.now().hour
    return QUIET_HOURS_START <= current_hour < QUIET_HOURS_END


def main():
    """Main cron job function."""
    logger.info("=" * 50)
    logger.info(f"Cron job started at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    # Check quiet hours
    if is_quiet_hours():
        logger.info(f"Quiet hours ({QUIET_HOURS_START}:00-{QUIET_HOURS_END}:00) - skipping")
        logger.info("=" * 50)
        return 0

    if not TOKEN:
        logger.error("TELEGRAM_BOT_TOKEN not set!")
        return 1

    try:
        # Load previously sent IDs
        sent = load_sent()
        logger.info(f"Loaded {len(sent)} previously sent listings")

        # Scrape all sources
        logger.info("Scraping all sources...")
        sources = {}

        logger.info("  - ArgenProp...")
        sources["argenprop"] = scrape_argenprop()

        # ZonaProp and MercadoLibre only work locally (Cloudflare blocks Railway IPs)
        if not os.getenv("RAILWAY_ENVIRONMENT"):
            logger.info("  - ZonaProp...")
            sources["zonaprop"] = scrape_zonaprop()

            logger.info("  - MercadoLibre...")
            sources["mercadolibre"] = scrape_mercadolibre()
        else:
            logger.info("  - Skipping ZonaProp/MercadoLibre (Railway environment)")

        # Close Playwright browser to free memory
        close_browser()
        gc.collect()  # Force garbage collection to release memory

        logger.info("  - Inmobusqueda...")
        sources["inmobusqueda"] = scrape_inmobusqueda()

        total = sum(len(v) for v in sources.values())
        logger.info(f"Found {total} total listings")

        # Find new apartments (not seen before)
        new_apartments = []
        for source_name, listings in sources.items():
            for ap in listings:
                if ap["id"] not in sent:
                    sent.add(ap["id"])
                    new_apartments.append(ap)

        logger.info(f"Found {len(new_apartments)} NEW apartments")

        # Get all registered users
        user_ids = get_all_user_ids()
        logger.info(f"Processing for {len(user_ids)} users")

        # Load existing queue and combine with new apartments
        queued_apartments = load_queue()
        apartments_to_process = new_apartments + queued_apartments

        if not apartments_to_process:
            logger.info("No new apartments and queue is empty")
            save_sent(sent)
            logger.info("=" * 50)
            return 0

        if new_apartments and queued_apartments:
            logger.info(f"Processing {len(new_apartments)} new + {len(queued_apartments)} queued apartments")
        elif new_apartments:
            logger.info(f"Processing {len(new_apartments)} new apartments")
        else:
            logger.info(f"No new apartments - processing {len(queued_apartments)} from queue")

        # Resolve ambiguous addresses (URL slug / detail page) before filtering,
        # so out-of-zone listings without a card address don't slip through
        unresolved = resolve_addresses(apartments_to_process)

        # Detail pages we couldn't read (Cloudflare/network): defer to a later
        # run instead of judging blind, up to 3 attempts per listing
        retry_later = []
        for ap in unresolved:
            ap["_resolve_attempts"] = ap.get("_resolve_attempts", 0) + 1
            if ap["_resolve_attempts"] <= 3:
                retry_later.append(ap)
        if retry_later:
            deferred_ids = {ap["id"] for ap in retry_later}
            apartments_to_process = [ap for ap in apartments_to_process
                                     if ap["id"] not in deferred_ids]
            logger.info(f"Deferring {len(retry_later)} listings with unreadable detail pages")

        # Process each user: filter first, then limit per source
        total_sent = 0
        overflow_apartments = []  # Track apartments that matched but weren't sent due to limit

        for user_id in user_ids:
            config = get_user_config(user_id)
            if not config.get("active", True):
                continue

            # First: filter apartments that match this user's criteria
            matching = [ap for ap in apartments_to_process if matches(ap, config)]
            logger.info(f"User {user_id}: {len(matching)}/{len(apartments_to_process)} apartments match filters")

            if not matching:
                continue

            # Then: limit to MAX_LISTINGS_PER_SOURCE per source
            source_counts = {}
            to_send = []
            user_overflow = []
            for ap in matching:
                source_name = ap.get("source", "unknown")
                current_count = source_counts.get(source_name, 0)
                if current_count >= MAX_LISTINGS_PER_SOURCE:
                    user_overflow.append(ap)
                    continue
                to_send.append(ap)
                source_counts[source_name] = current_count + 1

            # Track overflow (only from first user to avoid duplicates)
            if user_id == user_ids[0]:
                overflow_apartments = user_overflow

            logger.info(f"  Sending {len(to_send)} apartments (limited to {MAX_LISTINGS_PER_SOURCE}/source)")
            if user_overflow:
                logger.info(f"  Queuing {len(user_overflow)} overflow apartments for next run")

            for ap in to_send:
                logger.info(f"    -> {ap['url']}")
                try:
                    send_message(TOKEN, user_id, ap)
                    total_sent += 1
                except Exception as e:
                    logger.error(f"Failed to send to {user_id}: {e}")

        # Save updated sent set and queue overflow + deferred listings for next run
        save_sent(sent)
        save_queue(overflow_apartments + retry_later)
        logger.info(f"Saved {len(overflow_apartments) + len(retry_later)} apartments to queue")

        logger.info(f"Sent {total_sent} total notifications")
        logger.info("=" * 50)
        return 0

    except Exception as e:
        logger.error(f"Cron job failed: {e}", exc_info=True)
        return 1
    finally:
        # Ensure browser is closed
        try:
            close_browser()
        except:
            pass


if __name__ == "__main__":
    sys.exit(main())
