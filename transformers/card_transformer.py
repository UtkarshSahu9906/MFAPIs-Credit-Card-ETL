class CardTransformer:

    def clean_text(self, value):
        if not isinstance(value, str):
            return value

        value = " ".join(value.split())

        return value if value else None

    def clean_list(self, values):
        if not isinstance(values, list):
            return []

        cleaned_values = []
        seen = set()

        for value in values:
            cleaned_value = self.clean_text(value)

            if cleaned_value and cleaned_value.lower() not in seen:
                cleaned_values.append(cleaned_value)
                seen.add(cleaned_value.lower())

        return cleaned_values

    def transform_card(self, card):

        transformed_card = card.copy()

        # Clean text fields
        text_fields = [
            "issuer_name",
            "card_name",
            "description",
            "card_category"
        ]

        for field in text_fields:
            transformed_card[field] = self.clean_text(
                transformed_card.get(field)
            )

        # Clean list fields
        list_fields = [
            "features",
            "cashback_categories",
            "benefits"
        ]

        for field in list_fields:
            transformed_card[field] = self.clean_list(
                transformed_card.get(field)
            )

        # Clean URL fields
        url_fields = [
            "source_url",
            "image_url",
            "product_url",
            "application_url"
        ]

        for field in url_fields:
            transformed_card[field] = self.clean_text(
                transformed_card.get(field)
            )

        return transformed_card
