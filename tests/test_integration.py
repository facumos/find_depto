"""Integration tests for the apartment bot."""

import pytest
from unittest.mock import patch, Mock
import json

from filters import matches
from storage import load_sent, save_sent
import storage


class TestEndToEndFlow:
    """Tests that simulate the full bot flow."""

    @pytest.fixture
    def mock_listings(self):
        """Sample cochera listings as would come from the scraper."""
        return [
            {
                "id": "https://www.argenprop.com/cochera-1",
                "price": 150000,
                "rooms": None,
                "expensas": 30000,
                "address": "39 e/ 5 y 6",
                "url": "https://www.argenprop.com/cochera-1",
                "source": "argenprop"
            },
            {
                "id": "https://www.argenprop.com/cochera-2",
                "price": 800000,  # Too expensive
                "rooms": None,
                "expensas": 30000,
                "address": "40 e/ 6 y 7",
                "url": "https://www.argenprop.com/cochera-2",
                "source": "argenprop"
            },
            {
                "id": "https://www.argenprop.com/cochera-3",
                "price": 150000,
                "rooms": None,
                "expensas": 20000,
                "address": "50 y 10",  # Outside the zone
                "url": "https://www.argenprop.com/cochera-3",
                "source": "argenprop"
            },
            {
                "id": "https://www.argenprop.com/cochera-4",
                "price": 150000,
                "rooms": None,
                "expensas": 150000,  # Expensas too high
                "address": "40 e/ 6 y 7",
                "url": "https://www.argenprop.com/cochera-4",
                "source": "argenprop"
            },
            {
                "id": "https://www.argenprop.com/cochera-5",
                "price": 180000,
                "rooms": None,
                "expensas": None,
                "address": "7 y 41",
                "url": "https://www.argenprop.com/cochera-5",
                "source": "argenprop"
            },
        ]

    @pytest.fixture
    def criteria(self):
        """Test criteria for cocheras."""
        return {
            "max_price": 300000,
            "max_expensas": 100000
        }

    def test_filtering_flow(self, mock_listings, criteria):
        """Test that filtering correctly identifies matching listings."""
        matching = [ap for ap in mock_listings if matches(ap, criteria)]

        # Should match cochera-1 and cochera-5 only
        assert len(matching) == 2
        urls = {ap["url"] for ap in matching}
        assert "https://www.argenprop.com/cochera-1" in urls
        assert "https://www.argenprop.com/cochera-5" in urls

    def test_deduplication_flow(self, mock_listings, criteria, tmp_path, monkeypatch):
        """Test that already-sent listings are not processed again."""
        db_file = tmp_path / "sent.json"
        monkeypatch.setattr(storage, "DB_FILE", db_file)

        # Simulate first run - save one listing as already sent
        already_sent = {"https://www.argenprop.com/cochera-1"}
        save_sent(already_sent)

        # Load sent listings
        sent = load_sent()

        # Filter: matching + not already sent
        new_matching = [
            ap for ap in mock_listings
            if matches(ap, criteria) and ap["id"] not in sent
        ]

        # Should only get cochera-5 (cochera-1 was already sent)
        assert len(new_matching) == 1
        assert new_matching[0]["url"] == "https://www.argenprop.com/cochera-5"

    def test_full_check_and_notify_simulation(self, mock_listings, criteria, tmp_path, monkeypatch):
        """Simulate the full check_and_notify flow from main.py."""
        db_file = tmp_path / "sent.json"
        monkeypatch.setattr(storage, "DB_FILE", db_file)

        # Track what would be sent
        sent_notifications = []

        def mock_send_message(token, chat_id, ap):
            sent_notifications.append(ap)
            return {"ok": True}

        # Simulate check_and_notify logic
        sent = load_sent()
        new_count = 0

        for ap in mock_listings:
            if ap["id"] in sent:
                continue
            if not matches(ap, criteria):
                continue

            # Would send notification here
            mock_send_message("token", "chat_id", ap)
            sent.add(ap["id"])
            new_count += 1

        save_sent(sent)

        # Verify results
        assert new_count == 2
        assert len(sent_notifications) == 2

        # Run again - should find nothing new
        sent_notifications.clear()
        sent = load_sent()
        new_count = 0

        for ap in mock_listings:
            if ap["id"] in sent:
                continue
            if not matches(ap, criteria):
                continue

            mock_send_message("token", "chat_id", ap)
            sent.add(ap["id"])
            new_count += 1

        assert new_count == 0
        assert len(sent_notifications) == 0


class TestScraperIntegration:
    """Test scraper with mocked HTTP responses."""

    @patch('scrappers.argenprop.requests.get')
    def test_scrape_with_mock_html(self, mock_get):
        """Test scraper parses HTML correctly."""
        from scrappers.argenprop import scrape_argenprop

        # Sample HTML mimicking ArgenProp structure
        mock_html = """
        <html>
        <body>
            <div class="listing__item">
                <a href="/cochera-en-alquiler--10000001">
                    <div class="card__price">$450.000+ $70.000 expensas</div>
                </a>
            </div>
            <div class="listing__item">
                <a href="/cochera-en-alquiler--10000002">
                    <div class="card__price">$600.000+ $90.000 expensas</div>
                </a>
            </div>
        </body>
        </html>
        """

        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.text = mock_html
        mock_response.raise_for_status = Mock()
        mock_get.return_value = mock_response

        listings = scrape_argenprop(max_pages=1, delay=0)

        assert len(listings) == 2

        # Check first listing
        assert listings[0]["price"] == 450000
        assert listings[0]["expensas"] == 70000

        # Check second listing
        assert listings[1]["price"] == 600000
        assert listings[1]["expensas"] == 90000


class TestNotifierIntegration:
    """Test notifier message formatting."""

    @patch('notifier.requests.post')
    def test_notification_message_content(self, mock_post):
        """Verify notification message contains all required info."""
        from notifier import send_message

        mock_response = Mock()
        mock_response.json.return_value = {"ok": True}
        mock_response.raise_for_status = Mock()
        mock_post.return_value = mock_response

        listing = {
            "price": 450000,
            "rooms": 2,
            "expensas": 70000,
            "url": "https://www.argenprop.com/depto-test"
        }

        send_message("test_token", "test_chat", listing)

        # Get the message that was sent
        call_args = mock_post.call_args
        message_text = call_args[1]["json"]["text"]

        # Verify all info is present
        assert "450.000" in message_text
        assert "70.000" in message_text
        assert "https://www.argenprop.com/depto-test" in message_text
        assert "Nueva cochera" in message_text
        assert "La Plata" in message_text
