import re


class AxisCardTransformer:

    def normalize_card_name(self, card):

        name = re.sub(
            r"\s+",
            " ",
            card.get("card_name", "")
        ).strip()

        name = name.replace("AXIS BANK", "Axis Bank")

        name = name.replace("AXIS Bank", "Axis Bank")

        return name

    def transform(self, cards):

        transformed_cards = []

        for card in cards:

            transformed_card = card.copy()

            transformed_card["issuer_name"] = "Axis Bank"

            transformed_card["card_name"] = (
                self.normalize_card_name(card)
            )

            transformed_cards.append(transformed_card)

        return transformed_cards
