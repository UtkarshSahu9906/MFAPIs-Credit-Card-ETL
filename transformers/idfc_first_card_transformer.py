import re


class IDFCFirstCardTransformer:

    NAME_CORRECTIONS = {
        "quantum-plus-credit-card": "IDFC FIRST Quantum+ Credit Card",
        "business-max-credit-card": "IDFC FIRST Business MAX Credit Card",
        "business-multiplier-credit-card": "IDFC FIRST Business Multiplier Credit Card",
        "hello-cashback-credit-card": "IDFC FIRST Hello Cashback Credit Card",
        "metal-credit-card/gaj": "IDFC FIRST Gaj Credit Card",
        "diamond-reserve-credit-card": "IDFC FIRST Diamond Reserve Credit Card",
        "metal-credit-card/ashva": "IDFC FIRST Ashva Credit Card",
        "metal-credit-card/mayura": "IDFC FIRST Mayura Metal Credit Card",
        "FIRSTPrivateCreditCard": "IDFC FIRST Private Credit Card",
        "millennia": "IDFC FIRST Millennia Credit Card",
        "classic": "IDFC FIRST Classic Credit Card",
        "select": "IDFC FIRST Select Credit Card",
        "wealth": "IDFC FIRST Wealth Credit Card",
        "wow": "IDFC FIRST WOW Credit Card",
        "wow-black-credit-card": "IDFC FIRST WOW Black Credit Card",
        "secured-rupay-credit-card": "IDFC FIRST EA₹N Credit Card",
        "indigo-credit-card": "IDFC FIRST IndiGo Credit Card",
        "rupay-credit-card": "IDFC FIRST RuPay Credit Card",
        "hpcl-power-fuel-credit-card": "IDFC FIRST Power+ Fuel Credit Card",
        "swyp-emi-credit-card": "IDFC FIRST SWYP Credit Card",
        "lic-credit-card": "IDFC FIRST LIC Select Credit Card",
        "corporate-credit-card": "IDFC FIRST Corporate Credit Card",
        "purchase-credit-card": "IDFC FIRST Purchases Credit Card",
        "business-credit-card-sme": "IDFC FIRST SME Business Credit Card",
        "micro-enterprise-credit-card": "IDFC FIRST Micro Enterprise Credit Card",
        "wow/nri-credit-card": "IDFC FIRST WOW NRI Credit Card",
    }

    def clean_text(self, value):

        if not value:
            return ""

        return re.sub(
            r"\s+",
            " ",
            str(value)
        ).strip()

    def get_card_name(self, card):

        url = card.get("official_url", "").rstrip("/")

        path = url.split("/credit-card/", 1)

        if len(path) == 2:

            slug = path[1]

            if slug in self.NAME_CORRECTIONS:
                return self.NAME_CORRECTIONS[slug]

        return self.clean_text(card.get("card_name"))

    def transform(self, cards):

        transformed_cards = []

        for card in cards:

            transformed = card.copy()

            transformed["issuer_name"] = "IDFC FIRST Bank"

            transformed["card_name"] = self.get_card_name(card)

            transformed["description"] = self.clean_text(
                card.get("description")
            )

            transformed_cards.append(transformed)

        return transformed_cards
