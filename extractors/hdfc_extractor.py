import html as html_lib
import json
import os
import re
from datetime import datetime
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup


class HDFCExtractor:
    def __init__(self):
        self.url = "https://www.hdfcbank.com/personal/pay/cards/credit-cards"

        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (X11; Linux x86_64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
            "Accept": (
                "text/html,application/xhtml+xml,"
                "application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8"
            ),
            "Accept-Language": "en-US,en;q=0.9",
        }

        self.session = requests.Session()
        self.session.headers.update(self.headers)

    # Clean extracted text
    def clean_text(self, value):

        if not value:
            return None

        value = html_lib.unescape(value)

        value = BeautifulSoup(value, "html.parser").get_text(" ")

        value = re.sub(r"\s+", " ", value)

        return value.strip() or None

    # Fetch HDFC credit card listing page
    def fetch_page(self):

        try:
            response = self.session.get(self.url, timeout=20)

            response.raise_for_status()

            print("HDFC website fetched successfully!")

            return response.text

        except requests.RequestException as error:
            print(f"Error fetching HDFC website: {error}")

            return None

    # Validate extracted card data
    def validate_card(self, card):

        required_fields = ["issuer_name", "card_name", "product_url"]

        missing_fields = [field for field in required_fields if not card.get(field)]

        return missing_fields

    # Extract credit card information
    def extract_card_links(self, html):

        soup = BeautifulSoup(html, "html.parser")

        cards = soup.find_all("div", class_="card-wrap")

        unique_cards = {}

        valid_count = 0
        invalid_count = 0
        duplicate_count = 0

        for card in cards:
            # 1. Extract card name
            title = card.find("h3", class_="card-Title")

            card_name = self.clean_text(title.get_text()) if title else None

            # 2. Extract description
            description_tag = card.find("p", class_="card-desc")

            description = (
                self.clean_text(description_tag.get_text()) if description_tag else None
            )

            # 3. Extract image URL
            image = card.find("img", class_="card-pic")

            image_url = None

            if image:
                image_url = image.get("data-src") or image.get("src")

                if image_url:
                    image_url = urljoin(self.url, image_url)

            # 4. Extract card category
            category_tag = card.select_one(".rightcard-area .badge-cont .badge")

            card_category = (
                self.clean_text(category_tag.get_text()) if category_tag else None
            )

            # 5. Extract features
            features = []

            for feature in card.select(".features-box .features-list"):
                cleaned_feature = self.clean_text(feature.get_text())

                if cleaned_feature:
                    features.append(cleaned_feature)

            # 6. Extract cashback categories
            cashback_tag = card.select_one(".cashBack-text")

            cashback_categories = []

            if cashback_tag:
                cashback_text = self.clean_text(cashback_tag.get_text())

                if cashback_text:
                    cashback_categories = [
                        item.strip()
                        for item in cashback_text.split(",")
                        if item.strip()
                    ]

            # 7. Extract benefits
            benefits = []

            for benefit in card.select(".benefits-wrap .badge"):
                cleaned_benefit = self.clean_text(benefit.get_text())

                if cleaned_benefit:
                    benefits.append(cleaned_benefit)

            # 8. Extract product and application URLs
            product_url = None
            application_url = None

            for link in card.find_all("a", href=True):
                label = link.get("data-labeltext", "").strip().casefold()

                if label == "know more":
                    product_url = urljoin(self.url, link["href"])

                elif label == "apply now":
                    application_url = urljoin(self.url, link["href"])

            # 9. Prepare complete card record
            card_data = {
                "issuer_name": "HDFC Bank",
                "source_url": self.url,
                "extracted_at": datetime.now().isoformat(),
                "card_name": card_name,
                "description": description,
                "image_url": image_url,
                "card_category": card_category,
                "features": features,
                "cashback_categories": cashback_categories,
                "benefits": benefits,
                "product_url": product_url,
                "application_url": application_url,
            }

            # 10. Validate card information
            missing_fields = self.validate_card(card_data)

            if missing_fields:
                invalid_count += 1

                print(f"\nInvalid container #{invalid_count}")
                print(f"Card name: {card_name or 'Unknown'}")
                print(f"Missing fields: {missing_fields}")

                print("HTML preview:", card.prettify()[:300])

                continue

            # 11. Count valid records
            valid_count += 1

            # 12. Remove duplicate product URLs
            if product_url in unique_cards:
                duplicate_count += 1

                print(f"Duplicate skipped: {card_name}")

                continue

            unique_cards[product_url] = card_data

        # 13. Validation summary
        print("\n========== VALIDATION SUMMARY ==========")

        print(f"Valid records: {valid_count}")
        print(f"Invalid records: {invalid_count}")
        print(f"Duplicate records skipped: {duplicate_count}")
        print(f"Unique cards retained: {len(unique_cards)}")

        # 14. Display extracted information
        print("\n========== EXTRACTED HDFC CARDS ==========")

        for card_data in unique_cards.values():
            print("\nCard Name:", card_data["card_name"])
            print("Description:", card_data["description"])
            print("Category:", card_data["card_category"])
            print("Image URL:", card_data["image_url"])
            print("Features:", card_data["features"])
            print("Cashback:", card_data["cashback_categories"])
            print("Benefits:", card_data["benefits"])
            print("Product URL:", card_data["product_url"])
            print("Application URL:", card_data["application_url"])

            print("-" * 70)

        print("\nTotal containers found:", len(cards))

        print("Unique cards extracted:", len(unique_cards))

        return unique_cards

    # Save extracted data as raw JSON
    def save_raw_data(self, cards):

        os.makedirs("data/raw", exist_ok=True)

        file_path = "data/raw/hdfc_credit_cards.json"

        try:
            with open(file_path, "w", encoding="utf-8") as file:
                json.dump(list(cards.values()), file, indent=4, ensure_ascii=False)

            print(f"\nRaw data saved successfully: {file_path}")

            print(f"Total records saved: {len(cards)}")

        except (OSError, TypeError, ValueError) as error:
            print(f"Error saving raw data: {error}")

    # Fetch individual credit card page
    def fetch_card_page(self, card_url):

        try:
            response = self.session.get(card_url, timeout=20)

            response.raise_for_status()

            print(f"Successfully fetched: {card_url}")

            return response.text

        except requests.RequestException as error:
            print(f"Error fetching card page: {error}")

            return None


# Main execution
if __name__ == "__main__":
    extractor = HDFCExtractor()

    listing_html = extractor.fetch_page()

    if listing_html:
        unique_cards = extractor.extract_card_links(listing_html)

        extractor.save_raw_data(unique_cards)
