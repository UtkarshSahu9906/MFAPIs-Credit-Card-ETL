import json
from pathlib import Path
from urllib.parse import urlparse

from transformers.idfc_first_card_transformer import (
    IDFCFirstCardTransformer
)


RAW_FILE = Path("data/raw/idfc_first_credit_cards.json")

OUTPUT_FILE = Path(
    "data/processed/idfc_first_credit_cards_validated.json"
)


class IDFCFirstValidator:

    def __init__(self):
        self.transformer = IDFCFirstCardTransformer()

    def validate_url(self, url):

        if not url:
            return False

        parsed = urlparse(url)

        return (
            parsed.scheme in ["http", "https"]
            and bool(parsed.netloc)
        )

    def validate_card(self, card):

        errors = []

        if not card.get("card_name"):
            errors.append("Missing card name")

        if card.get("issuer_name") != "IDFC FIRST Bank":
            errors.append("Invalid issuer")

        if not self.validate_url(card.get("official_url")):
            errors.append("Missing/Invalid official URL")

        if not card.get("description"):
            errors.append("Missing description")

        return errors

    def validate(self):

        with RAW_FILE.open(
            "r",
            encoding="utf-8"
        ) as file:

            raw_cards = json.load(file)

        cards = self.transformer.transform(raw_cards)

        valid_records = []
        invalid_records = []

        seen_names = set()

        duplicate_count = 0

        for card in cards:

            name_key = card["card_name"].strip().lower()

            if name_key in seen_names:

                duplicate_count += 1

                invalid_records.append({
                    "card_name": card["card_name"],
                    "errors": ["Duplicate card name"]
                })

                continue

            seen_names.add(name_key)

            errors = self.validate_card(card)

            if errors:

                invalid_records.append({
                    "card_name": card["card_name"],
                    "errors": errors
                })

            else:

                valid_records.append(card)

        OUTPUT_FILE.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        with OUTPUT_FILE.open(
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                valid_records,
                file,
                indent=4,
                ensure_ascii=False
            )

        print("\n========== IDFC FIRST VALIDATION SUMMARY ==========")

        print("Total records:", len(cards))
        print("Valid records:", len(valid_records))
        print("Invalid records:", len(invalid_records))
        print("Duplicate names:", duplicate_count)

        if invalid_records:

            print("\n========== INVALID RECORDS ==========")

            for record in invalid_records:

                print(
                    record["card_name"],
                    "|",
                    record["errors"]
                )

        print("\nValidated output:", OUTPUT_FILE)

        return valid_records


if __name__ == "__main__":

    validator = IDFCFirstValidator()
    validator.validate()
