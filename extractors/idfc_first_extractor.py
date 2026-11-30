import json
import logging
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from bs4 import BeautifulSoup


class IDFCFirstExtractor:

    BASE_URL = "https://www.idfcfirst.bank.in"

    CARD_URLS = [
        "/credit-card/quantum-plus-credit-card",
        "/credit-card/business-max-credit-card",
        "/credit-card/business-multiplier-credit-card",
        "/credit-card/hello-cashback-credit-card",
        "/credit-card/metal-credit-card/gaj",
        "/credit-card/diamond-reserve-credit-card",
        "/credit-card/metal-credit-card/ashva",
        "/credit-card/metal-credit-card/mayura",
        "/credit-card/FIRSTPrivateCreditCard",
        "/credit-card/millennia",
        "/credit-card/classic",
        "/credit-card/select",
        "/credit-card/wealth",
        "/credit-card/wow",
        "/credit-card/wow-black-credit-card",
        "/credit-card/secured-rupay-credit-card",
        "/credit-card/indigo-credit-card",
        "/credit-card/rupay-credit-card",
        "/credit-card/hpcl-power-fuel-credit-card",
        "/credit-card/swyp-emi-credit-card",
        "/credit-card/lic-credit-card",
        "/credit-card/corporate-credit-card",
        "/credit-card/purchase-credit-card",
        "/credit-card/business-credit-card-sme",
        "/credit-card/micro-enterprise-credit-card",
        "/credit-card/wow/nri-credit-card",
    ]

    OUTPUT_FILE = Path("data/raw/idfc_first_credit_cards.json")

    def __init__(self):

        self.session = requests.Session()

        self.session.headers.update({
            "User-Agent": "Mozilla/5.0"
        })

        self.logger = logging.getLogger(__name__)

    def clean_text(self, value):

        if not value:
            return ""

        return re.sub(
            r"\s+",
            " ",
            str(value)
        ).strip()

    def extract_json_ld(self, soup):

        products = []

        for script in soup.find_all(
            "script",
            type="application/ld+json"
        ):

            try:

                data = json.loads(script.string or script.get_text())

                objects = data if isinstance(data, list) else [data]

                for item in objects:

                    if not isinstance(item, dict):
                        continue

                    if "@graph" in item:
                        objects.extend(
                            obj for obj in item["@graph"]
                            if isinstance(obj, dict)
                        )

                    item_type = item.get("@type", [])

                    if isinstance(item_type, str):
                        item_type = [item_type]

                    if any(
                        value in item_type
                        for value in [
                            "FinancialProduct",
                            "CreditCard",
                            "Product"
                        ]
                    ):

                        products.append(item)

            except (json.JSONDecodeError, TypeError, AttributeError):
                continue

        return products

    def extract_fees_and_benefits(self, soup):

        page_text = soup.get_text(
            " ",
            strip=True
        )

        page_text = self.clean_text(page_text)

        fees_and_benefits = []

        keywords = [
            "joining fee",
            "annual fee",
            "membership fee",
            "lifetime-free",
            "lifetime free",
            "fuel surcharge",
            "welcome voucher",
            "cashback",
            "lounge access",
            "reward points",
            "forex markup",
            "late payment charges",
            "overlimit charges",
        ]

        for keyword in keywords:

            matches = re.finditer(
                re.escape(keyword),
                page_text,
                re.IGNORECASE
            )

            for match in matches:

                start = max(0, match.start() - 150)
                end = min(
                    len(page_text),
                    match.end() + 500
                )

                fees_and_benefits.append({
                    "keyword": keyword,
                    "details": page_text[start:end]
                })

        return fees_and_benefits

    def extract_card(self, path):

        url = self.BASE_URL + path

        print(f"\nExtracting: {url}")

        for attempt in range(3):

            try:

                response = self.session.get(
                    url,
                    timeout=30
                )

                response.raise_for_status()

                break

            except requests.RequestException as error:

                self.logger.warning(
                    "Attempt %s failed for %s: %s",
                    attempt + 1,
                    url,
                    error
                )

                if attempt == 2:
                    raise

                time.sleep(2)

        soup = BeautifulSoup(
            response.text,
            "html.parser"
        )

        products = self.extract_json_ld(soup)

        # Prefer CreditCard or FinancialProduct data.
        product = None

        for item in products:

            item_type = item.get("@type", [])

            if isinstance(item_type, str):
                item_type = [item_type]

            if (
                "CreditCard" in item_type
                or "FinancialProduct" in item_type
            ):
                product = item
                break

        if product is None and products:
            product = products[0]

        title = (
            product.get("name")
            if product
            else None
        )

        if not title and soup.title:
            title = soup.title.get_text(strip=True)

        description = (
            product.get("description")
            if product
            else None
        )

        if not description:

            meta = soup.find(
                "meta",
                attrs={"name": "description"}
            )

            if meta:
                description = meta.get("content")

        fees_url = (
            product.get("feesAndCommissionsSpecification")
            if product
            else None
        )

        record = {
            "card_name": self.clean_text(title),
            "issuer": "IDFC FIRST Bank",
            "official_url": url,
            "source_url": url,
            "description": self.clean_text(description),
            "fees_url": fees_url,
            "product_type": (
                product.get("@type")
                if product
                else None
            ),
            "json_ld": products,
            "fees_and_benefits": self.extract_fees_and_benefits(soup),
            "extracted_at": datetime.now(
                timezone.utc
            ).isoformat(),
        }

        print("Card:", record["card_name"])
        print("JSON-LD objects:", len(products))

        return record

    def extract_all(self):

        records = []
        failed_urls = []

        for path in self.CARD_URLS:

            try:

                record = self.extract_card(path)

                if not record["card_name"]:
                    print("Skipped: Card name not found")
                    failed_urls.append(path)
                    continue

                records.append(record)

            except Exception as error:

                print("Extraction failed:", path)
                print("Reason:", error)

                failed_urls.append(path)

        self.OUTPUT_FILE.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        with self.OUTPUT_FILE.open(
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                records,
                file,
                indent=4,
                ensure_ascii=False
            )

        print("\n========== IDFC FIRST EXTRACTION SUMMARY ==========")
        print("Total URLs:", len(self.CARD_URLS))
        print("Records extracted:", len(records))
        print("Failed URLs:", len(failed_urls))
        print("Output:", self.OUTPUT_FILE)

        if failed_urls:
            print("\n========== FAILED URLS ==========")

            for url in failed_urls:
                print(url)

        return records


if __name__ == "__main__":

    logging.basicConfig(
        level=logging.INFO
    )

    extractor = IDFCFirstExtractor()
    extractor.extract_all()
