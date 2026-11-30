import re


class SBICardTransformer:

    def normalize_card_name(self, card):

        name = re.sub(
            r"\s+",
            " ",
            card.get("card_name", "")
        ).strip()

        name = name.replace("SBI CARD", "SBI Card")
        name = name.replace("SBI card", "SBI Card")

        return name

    def transform(self, cards):

        transformed_cards = []

        for card in cards:

            transformed_card = card.copy()

            transformed_card["issuer_name"] = "SBI Card"

            transformed_card["card_name"] = (
                self.normalize_card_name(card)
            )

            transformed_cards.append(transformed_card)

        return transformed_cards
