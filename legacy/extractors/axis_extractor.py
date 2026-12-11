import json
import logging
import os
import time
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup


class AxisExtractor:

    def __init__(self):

        self.base_url = "https://www.axis.bank.in"

        self.listing_url = (
            "https://www.axis.bank.in/cards/credit-card"
        )

        self.output_file = "data/raw/axis_credit_cards.json"

        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (X11; Linux x86_64) "
                "AppleWebKit/537.36 "
                "(KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            )
        }

        self.session = requests.Session()
        self.session.headers.update(self.headers)

        self.excluded_keywords = [
            "refer-and-earn",
            "referral-program",
            "instant-loan",
            "airport-lounge-access-credit-card",
            "lifetime-free-credit-card",
            "lifestyle-credit-cards",
            "travel-credit-card",
            "dining-credit-card",
        ]

        logging.basicConfig(
            level=logging.INFO,
            format="%(levelname)s: %(message)s"
        )

    def fetch_page(self, url):

        for attempt in range(3):

            try:
                response = self.session.get(
                    url,
                    timeout=30
                )

                response.raise_for_status()

                return response.text

            except requests.RequestException as error:

                logging.warning(
                    "Request failed (%s/3): %s",
                    attempt + 1,
                    error
                )

                if attempt < 2:
                    time.sleep(2)

        return None

    def is_valid_product_url(self, url):

        parsed_url = urlparse(url)

        if parsed_url.netloc not in (
            "www.axis.bank.in",
            "axis.bank.in"
        ):
            return False

        path = parsed_url.path.lower()

        if not path.startswith("/cards/credit-card/"):
            return False

        if path.rstrip("/") == "/cards/credit-card":
            return False

        if any(
            keyword in path
            for keyword in self.excluded_keywords
        ):
            return False

        return True

    def extract_product_urls(self):

        logging.info("Starting Axis Bank listing extraction...")

        html = self.fetch_page(self.listing_url)

        if not html:
            logging.error("Unable to fetch listing page.")
            return []

        soup = BeautifulSoup(html, "html.parser")

        product_urls = set()

        for anchor in soup.find_all("a", href=True):

            product_url = urljoin(
                self.base_url,
                anchor["href"]
            )

            product_url = product_url.split("#")[0]
            product_url = product_url.split("?")[0]

            if self.is_valid_product_url(product_url):
                product_urls.add(product_url.rstrip("/"))

        product_urls = sorted(product_urls)

        logging.info(
            "Unique product URLs found: %s",
            len(product_urls)
        )

        return product_urls

    def extract_product_details(self, product_url):

        html = self.fetch_page(product_url)

        if not html:
            logging.warning(
                "Skipping inaccessible product: %s",
                product_url
            )
            return None

        soup = BeautifulSoup(html, "html.parser")

        h1 = soup.find("h1")

        description_tag = soup.find(
            "meta",
            attrs={"name": "description"}
        )

        image_tag = soup.find(
            "meta",
            attrs={"property": "og:image"}
        )

        card_name = (
            h1.get_text(" ", strip=True)
            if h1
            else None
        )

        description = (
            description_tag.get("content", "").strip()
            if description_tag
            else None
        )

        image_url = (
            urljoin(
                self.base_url,
                image_tag.get("content", "")
            )
            if image_tag and image_tag.get("content")
            else None
        )

        if not card_name:
            logging.warning(
                "Card name missing: %s",
                product_url
            )
            return None

        if "credit card" not in card_name.lower():
            logging.warning(
                "Not a credit-card product: %s",
                card_name
            )
            return None

        return {
            "issuer_name": "Axis Bank",
            "card_name": card_name,
            "description": description,
            "image_url": image_url,
            "card_category": None,
            "features": [],
            "cashback_categories": [],
            "benefits": [],
            "product_url": product_url,
            "application_url": None,
            "source_url": product_url,
            "extracted_at": datetime.now(
                timezone.utc
            ).isoformat(),
        }

    def save_raw_data(self, cards):

        os.makedirs(
            os.path.dirname(self.output_file),
            exist_ok=True
        )

        with open(
            self.output_file,
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                cards,
                file,
                indent=4,
                ensure_ascii=False
            )

        logging.info(
            "Raw data saved: %s",
            self.output_file
        )

    def extract(self):

        product_urls = self.extract_product_urls()

        extracted_cards = []
        seen_names = set()

        for index, product_url in enumerate(
            product_urls,
            start=1
        ):

            logging.info(
                "Processing product %s/%s",
                index,
                len(product_urls)
            )

            card = self.extract_product_details(
                product_url
            )

            if not card:
                continue

            normalized_name = card["card_name"].lower()

            if normalized_name in seen_names:
                logging.info(
                    "Duplicate card skipped: %s",
                    card["card_name"]
                )
                continue

            seen_names.add(normalized_name)

            extracted_cards.append(card)

            time.sleep(0.5)

        self.save_raw_data(extracted_cards)

        print("\n========== AXIS EXTRACTION SUMMARY ==========")
        print(f"Product URLs found: {len(product_urls)}")
        print(f"Cards extracted: {len(extracted_cards)}")
        print(f"Output file: {self.output_file}")


if __name__ == "__main__":

    extractor = AxisExtractor()
    extractor.extract()
