import json
from pathlib import Path
from urllib.parse import urlparse


RAW_FILE = Path("data/raw/sbi_credit_cards.json")
PROCESSED_FILE = Path("data/processed/sbi_credit_cards_validated.json")


def validate_sbi_cards():

    with RAW_FILE.open("r", encoding="utf-8") as file:
        cards = json.load(file)

    valid_cards = []
    invalid_cards = []
    duplicate_cards = []
    url_warnings = []

    seen_names = set()
    seen_urls = {}

    for card in cards:

        missing_fields = []

        card_name = (card.get("card_name") or "").strip()
        product_url = card.get("official_url")

        if not card_name:
            missing_fields.append("card_name")

        if not product_url:
            missing_fields.append("official_url")

        elif not product_url.startswith(("http://", "https://")):
            missing_fields.append("valid_official_url")

        else:
            parsed_url = urlparse(product_url)

            if not parsed_url.netloc:
                missing_fields.append("valid_official_url")

        normalized_name = card_name.lower()

        if normalized_name and normalized_name in seen_names:
            duplicate_cards.append(card_name)
            continue

        if normalized_name:
            seen_names.add(normalized_name)

        if product_url:

            if product_url in seen_urls:
                url_warnings.append({
                    "card_name": card_name,
                    "shared_with": seen_urls[product_url],
                    "url": product_url
                })

            else:
                seen_urls[product_url] = card_name

        if missing_fields:

            invalid_cards.append({
                "card_name": card_name or "Unknown",
                "missing_fields": missing_fields
            })

        else:
            valid_cards.append(card)

    PROCESSED_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with PROCESSED_FILE.open("w", encoding="utf-8") as file:
        json.dump(
            valid_cards,
            file,
            indent=4,
            ensure_ascii=False
        )

    print("\n========== SBI VALIDATION SUMMARY ==========")

    print(f"Total records: {len(cards)}")
    print(f"Valid records: {len(valid_cards)}")
    print(f"Invalid records: {len(invalid_cards)}")
    print(f"Duplicate names skipped: {len(duplicate_cards)}")
    print(f"Shared URL warnings: {len(url_warnings)}")

    print("\n========== INVALID RECORDS ==========")

    for record in invalid_cards:
        print(
            f"{record['card_name']} | "
            f"Missing/Invalid: {record['missing_fields']}"
        )

    print("\n========== DUPLICATE NAMES ==========")

    for name in duplicate_cards:
        print(f"Duplicate skipped: {name}")

    print("\n========== SHARED URL WARNINGS ==========")

    for warning in url_warnings:
        print(
            f"{warning['card_name']} shares URL with "
            f"{warning['shared_with']}"
        )

    print("\nValidated data saved to:", PROCESSED_FILE)


if __name__ == "__main__":
    validate_sbi_cards()
