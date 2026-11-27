import json

from transformers.card_transformer import CardTransformer


def main():
    # Load raw HDFC data
    with open("data/raw/hdfc_credit_cards.json", "r", encoding="utf-8") as file:
        raw_cards = json.load(file)

    transformer = CardTransformer()
    dirty_card = {
        "issuer_name": "  HDFC Bank  ",
        "card_name": "  PIXEL   Play Credit Card  ",
        "description": "  Cashback    Benefits  ",
        "card_category": " Lifetime Free ",
        "features": [
            " Cashback ",
            "Dining",
            "cashback",
            "",
            " Shopping "
        ],
        "cashback_categories": [],
        "benefits": [" Shopping ", "Dining", "Shopping"],
        "source_url": " https://example.com ",
        "image_url": None,
        "product_url": " https://example.com/card ",
        "application_url": None,
        "extracted_at": "2026-11-28T03:45:43"
    }

    cleaned_card = transformer.transform_card(dirty_card)

    print("\n========== DIRTY DATA TEST ==========")
    print(json.dumps(cleaned_card, indent=4))

    transformed_cards = []

    for card in raw_cards:
        transformed_card = transformer.transform_card(card)
        transformed_cards.append(transformed_card)

    # Display first record before and after transformation
    print("\n========== RAW CARD ==========")
    print(json.dumps(raw_cards[0], indent=4, ensure_ascii=False))

    print("\n========== TRANSFORMED CARD ==========")
    print(json.dumps(transformed_cards[0], indent=4, ensure_ascii=False))

    print("\n========== TRANSFORMATION SUMMARY ==========")
    print(f"Raw records: {len(raw_cards)}")
    print(f"Transformed records: {len(transformed_cards)}")


if __name__ == "__main__":
    main()
