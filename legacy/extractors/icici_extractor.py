import json
import os
from datetime import datetime, timezone
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup


class ICICIExtractor:
    def __init__(self):

        self.url = "https://www.icici.bank.in/personal-banking/cards/credit-card"

        self.headers = {"User-Agent": "Mozilla/5.0"}

        self.session = requests.Session()
        self.session.headers.update(self.headers)

        self.excluded_keywords = [
            "benefits-and-features",
            "pre-approved",
            "personal-loan",
            "generate-pin",
            "credit-limit-increase",
            "emi-calculator",
            "cancellation",
            "documents",
            "do-not-call",
            "list-of-branches",
            "/faqs",
            "/experience",
            "/rewards",
            "emi-products",
            "block-credit-card",
            "credit-builder-programme",
            "/fuel",
        ]

        self.excluded_names = [
            "fuel credit cards",
            "credit card benefits",
            "credit card benefits credit card benefits",
            "generate pin",
            "credit limit increase",
            "emi calculator",
            "card cancellation",
            "t&c",
            "view",
            "list of branches",
            "view all faqs",
        ]

    def extract_cards(self):

        response = self.session.get(self.url, timeout=30)

        response.raise_for_status()

        soup = BeautifulSoup(response.text, "html.parser")

        cards = []
        seen_urls = set()

        for link in soup.find_all("a", href=True):
            card_name = link.get_text(" ", strip=True)

            product_url = urljoin(self.url, link["href"])

            normalized_name = " ".join(card_name.lower().split())

            normalized_url = product_url.lower()

            if not card_name:
                continue

            if "/personal-banking/cards/credit-card/" not in normalized_url:
                continue

            if any(keyword in normalized_url for keyword in self.excluded_keywords):
                continue

            if normalized_name in self.excluded_names:
                continue

            if product_url in seen_urls:
                continue

            seen_urls.add(product_url)

            cards.append(
                {
                    "issuer_name": "ICICI Bank",
                    "source_url": self.url,
                    "extracted_at": datetime.now(timezone.utc).isoformat(),
                    "card_name": card_name,
                    "description": None,
                    "image_url": None,
                    "card_category": None,
                    "features": [],
                    "cashback_categories": [],
                    "benefits": [],
                    "product_url": product_url,
                    "application_url": None,
                }
            )

        return cards

    def save_raw_data(self, cards):

        os.makedirs("data/raw", exist_ok=True)

        output_file = "data/raw/icici_credit_cards.json"

        with open(output_file, "w", encoding="utf-8") as file:
            json.dump(cards, file, indent=4, ensure_ascii=False)

        print(f"Raw data saved: {output_file}")

    def run(self):

        print("Starting ICICI extraction...")

        cards = self.extract_cards()

        print(f"Total unique cards extracted: {len(cards)}")

        for card in cards:
            print(card["card_name"], "->", card["product_url"])

        self.save_raw_data(cards)

        return cards


if __name__ == "__main__":
    extractor = ICICIExtractor()
    extractor.run()
