import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


class SBIExtractor:
    BASE_URL = "https://www.sbicard.com"

    CATALOGUE_URL = (
        "https://www.sbicard.com/"
        "json/templatedata/cards-catalog-en.json"
    )

    OUTPUT_FILE = Path("data/raw/sbi_credit_cards.json")

    def __init__(self):
        self.session = requests.Session()

        retry_strategy = Retry(
            total=3,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["GET"],
        )

        adapter = HTTPAdapter(max_retries=retry_strategy)

        self.session.mount("https://", adapter)
        self.session.mount("http://", adapter)

        self.session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 "
                "(X11; Linux x86_64) "
                "AppleWebKit/537.36 "
                "(KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
            "Accept": "application/json",
        })

        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s - %(levelname)s - %(message)s",
        )

        self.logger = logging.getLogger(__name__)

    def fetch_catalogue(self):
        self.logger.info("Starting SBI Card catalogue extraction...")

        response = self.session.get(
            self.CATALOGUE_URL,
            timeout=30,
        )

        response.raise_for_status()

        cards = response.json()

        if not isinstance(cards, list):
            raise ValueError(
                "Unexpected SBI catalogue format. Expected a list."
            )

        self.logger.info(
            "Total catalogue records received: %s",
            len(cards),
        )

        return cards

    def extract_card_url(self, card):
        cta_sections = card.get("ctaSection") or []

        for cta in cta_sections:
            relative_url = cta.get("externalurl")

            if relative_url:
                return urljoin(self.BASE_URL, relative_url)

        return None

    def transform_catalogue_record(self, card, extracted_at):
        card_name = (card.get("name") or "").strip()

        official_url = self.extract_card_url(card)

        return {
            "card_name": card_name,
            "issuer": "SBI Card",
            "official_url": official_url,
            "source_url": self.CATALOGUE_URL,
            "extracted_at": extracted_at,

            "annual_fee": card.get("annualFeeAmount"),
            "annual_fee_label": card.get("annualFeeLabel"),

            "card_image": (
                urljoin(self.BASE_URL, card["cardImage"])
                if card.get("cardImage")
                else None
            ),

            "card_image_alt_text": card.get("cardImageAltText"),

            "card_launch_date": card.get("cardLaunchDate"),

            "is_compare": card.get("isCompare"),
            "is_online": card.get("isOnline"),
            "is_core_card": card.get("isCoreCard"),

            "category_lookup": card.get("categoryLookup", []),
            "key_highlights_lookup": card.get(
                "keyHighlightsLookup", []
            ),
            "filter_benefits_lookup": card.get(
                "filterBenefitsLookup", []
            ),
            "key_points_icon_lookup": card.get(
                "keyPointsIconLookup", []
            ),

            # Preserve the original catalogue record.
            "raw_data": card,
        }

    def save_raw_data(self, records):
        self.OUTPUT_FILE.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        with self.OUTPUT_FILE.open(
            "w",
            encoding="utf-8",
        ) as file:
            json.dump(
                records,
                file,
                indent=4,
                ensure_ascii=False,
            )

        self.logger.info(
            "Saved %s records to %s",
            len(records),
            self.OUTPUT_FILE,
        )

    def extract(self):
        try:
            raw_cards = self.fetch_catalogue()

            extracted_at = datetime.now(
                timezone.utc
            ).isoformat()

            extracted_cards = []

            for card in raw_cards:
                extracted_cards.append(
                    self.transform_catalogue_record(
                        card,
                        extracted_at,
                    )
                )

            missing_urls = [
                card for card in extracted_cards
                if not card["official_url"]
            ]

            self.save_raw_data(extracted_cards)

            print("\n========== SBI EXTRACTION SUMMARY ==========")
            print("Records extracted:", len(extracted_cards))
            print(
                "Records with URLs:",
                len(extracted_cards) - len(missing_urls),
            )
            print("Records without URLs:", len(missing_urls))

            print("\n========== CARD NAMES ==========")

            for index, card in enumerate(
                extracted_cards,
                start=1,
            ):
                print(
                    f"{index}. {card['card_name']} "
                    f"| {card['official_url']}"
                )

            print("\nPipeline extraction status: SUCCESS")

            return extracted_cards

        except requests.RequestException as error:
            self.logger.exception(
                "SBI catalogue request failed: %s",
                error,
            )
            raise

        except Exception as error:
            self.logger.exception(
                "SBI extraction failed: %s",
                error,
            )
            raise


if __name__ == "__main__":
    extractor = SBIExtractor()
    extractor.extract()
