import json


RAW_FILE = "data/raw/axis_credit_cards.json"


def validate_axis_cards():

    with open(RAW_FILE, "r", encoding="utf-8") as file:
        cards = json.load(file)

    valid_cards = []
    invalid_cards = []
    duplicate_cards = []

    seen_urls = set()
    seen_names = set()

    for card in cards:

        missing_fields = []

        card_name = card.get("card_name")
        product_url = card.get("product_url")

        if not card_name:
            missing_fields.append("card_name")

        if not product_url:
            missing_fields.append("product_url")

        if product_url and product_url in seen_urls:
            duplicate_cards.append(card_name)
            continue

        if card_name and card_name.lower() in seen_names:
            duplicate_cards.append(card_name)
            continue

        if product_url:
            seen_urls.add(product_url)

        if card_name:
            seen_names.add(card_name.lower())

        if product_url and not product_url.startswith(
            "https://www.axis.bank.in/cards/credit-card/"
        ):
            missing_fields.append("valid_product_url")

        if missing_fields:

            invalid_cards.append({
                "card_name": card_name or "Unknown",
                "missing_fields": missing_fields
            })

        else:
            valid_cards.append(card)

    with open(RAW_FILE, "w", encoding="utf-8") as file:
        json.dump(
            valid_cards,
            file,
            indent=4,
            ensure_ascii=False
        )

    print("\n========== AXIS VALIDATION SUMMARY ==========")
    print(f"Valid records: {len(valid_cards)}")
    print(f"Invalid records: {len(invalid_cards)}")
    print(f"Duplicate records skipped: {len(duplicate_cards)}")

    for record in invalid_cards:
        print(
            f"Invalid card: {record['card_name']} | "
            f"Missing: {record['missing_fields']}"
        )

    for name in duplicate_cards:
        print(f"Duplicate skipped: {name}")


if __name__ == "__main__":
    validate_axis_cards()
