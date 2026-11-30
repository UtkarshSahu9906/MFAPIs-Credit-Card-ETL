import re


class ICICICardTransformer:
    CARD_NAME_MAPPING = {
        "sapphiro": "ICICI Sapphiro Credit Card",
        "rubyx": "ICICI Rubyx Credit Card",
        "coral": "ICICI Coral Credit Card",
        "times black": "ICICI Times Black Credit Card",
        "emeralde": "ICICI Emeralde Credit Card",
        "platinum chip": "ICICI Platinum Chip Credit Card",
        "amazon pay": "ICICI Amazon Pay Credit Card",
        "hpcl super saver": "ICICI HPCL Super Saver Credit Card",
        "hpcl coral": "ICICI HPCL Coral Credit Card",
        "expression": "ICICI Expressions Credit Card",
        "chennai super kings": "ICICI Chennai Super Kings Credit Card",
        "parakram select": "ICICI Parakram Select Credit Card",
        "parakram": "ICICI Parakram Credit Card",
        "alumni": "ICICI Alumni Credit Card",
    }

    def normalize_card_name(self, card):

        name = re.sub(r"\s+", " ", card.get("card_name", "")).strip()

        url = card.get("product_url", "").lower()

        url_rules = [
            ("emirates-emeralde", "ICICI Emirates Emeralde Credit Card"),
            ("emirates-sapphiro", "ICICI Emirates Sapphiro Credit Card"),
            ("emirates-rubyx", "ICICI Emirates Skywards Rubyx Credit Card"),
            ("adani-icici-card/signature", "ICICI Adani One Signature Credit Card"),
            ("adani-icici-card/platinum", "ICICI Adani One Platinum Credit Card"),
            ("makemytrip/signature", "ICICI MakeMyTrip Signature Credit Card"),
            ("makemytrip/platinum", "ICICI MakeMyTrip Platinum Credit Card"),
            ("makemytrip-icici-credit-card", "ICICI MakeMyTrip Credit Card"),
            ("hpcl-coral", "ICICI HPCL Coral Credit Card"),
            ("coral-rupay", "ICICI Coral RuPay Credit Card"),
            (
                "credit-card-against-fixed-deposit",
                "ICICI Credit Card Against Fixed Deposit",
            ),
            ("rupay-credit-card", "ICICI RuPay Credit Card"),
            ("1838-reserve", "ICICI 1838 Reserve Credit Card"),
            ("expressions-card", "ICICI Expressions Credit Card"),
        ]

        for keyword, normalized_name in url_rules:
            if keyword in url:
                return normalized_name

        name_lower = name.lower()

        if "adani one signature" in name_lower:
            return "ICICI Adani One Signature Credit Card"

        if "adani one platinum" in name_lower:
            return "ICICI Adani One Platinum Credit Card"

        if "express interest" in name_lower:
            return "ICICI 1838 Reserve Credit Card"

        for keyword, normalized_name in self.CARD_NAME_MAPPING.items():
            if keyword in name_lower:
                return normalized_name

        return name

    def transform(self, cards):

        transformed_cards = []

        for card in cards:
            transformed_card = card.copy()

            transformed_card["card_name"] = self.normalize_card_name(card)

            transformed_cards.append(transformed_card)

        return transformed_cards
