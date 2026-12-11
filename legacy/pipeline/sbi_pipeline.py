import hashlib
import json
import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from config.database import SessionLocal
from models import Benefit, CreditCard, ETLRun, Issuer, SourceHistory
from transformers.sbi_card_transformer import SBICardTransformer


VALIDATED_FILE = "data/processed/sbi_credit_cards_validated.json"

ISSUER_NAME = "SBI Card"
ISSUER_WEBSITE = "https://www.sbicard.com/"


def get_extracted_at(value):

    if not value:
        return datetime.now(timezone.utc)

    extracted_at = datetime.fromisoformat(value)

    if extracted_at.tzinfo is None:
        extracted_at = extracted_at.replace(tzinfo=timezone.utc)

    return extracted_at


def convert_annual_fee(value):

    if value is None:
        return None

    fee = str(value).strip()

    if not fee:
        return None

    fee = fee.replace(",", "")
    fee = re.sub(r"[^0-9.]", "", fee)

    if not fee:
        return None

    try:
        return Decimal(fee)

    except InvalidOperation:
        return None


def get_card_category(card):

    categories = card.get("category_lookup") or []

    category_names = [
        item.get("category", "").strip()
        for item in categories
        if item.get("category")
    ]

    if not category_names:
        return None

    # CreditCard.card_category has a maximum length of 50.
    return category_names[0][:50]


def get_benefits(card):

    key_points = card.get("key_points_icon_lookup") or []

    benefits = []

    for item in key_points:

        description = item.get("keyPointsText", "").strip()

        if description:
            benefits.append(description)

    return list(set(benefits))


def generate_content_hash(card):

    important_fields = [
        "issuer_name",
        "card_name",
        "official_url",
        "annual_fee",
        "category_lookup",
        "key_points_icon_lookup",
        "key_highlights_lookup",
        "filter_benefits_lookup",
    ]

    relevant_data = {
        field: card.get(field)
        for field in important_fields
    }

    card_json = json.dumps(
        relevant_data,
        sort_keys=True,
        ensure_ascii=False
    )

    return hashlib.sha256(
        card_json.encode("utf-8")
    ).hexdigest()


def synchronize_benefits(session, card_id, benefits):

    existing_benefits = (
        session.query(Benefit)
        .filter_by(card_id=card_id)
        .all()
    )

    existing_map = {
        benefit.benefit_description: benefit
        for benefit in existing_benefits
    }

    new_benefits = set(benefits)

    for benefit_name in new_benefits:

        if benefit_name not in existing_map:

            session.add(
                Benefit(
                    card_id=card_id,
                    benefit_type="GENERAL",
                    benefit_description=benefit_name,
                )
            )

    for benefit_name, benefit in existing_map.items():

        if benefit_name not in new_benefits:
            session.delete(benefit)


def run_sbi_pipeline():

    session = SessionLocal()

    records_extracted = 0
    records_loaded = 0

    try:

        # 1. Read validated JSON records
        with open(
            VALIDATED_FILE,
            "r",
            encoding="utf-8"
        ) as file:

            raw_cards = json.load(file)

        records_extracted = len(raw_cards)

        # 2. Create ETL run
        etl_run = ETLRun(
            status="RUNNING",
            records_extracted=records_extracted,
            records_loaded=0,
        )

        session.add(etl_run)
        session.flush()

        # 3. Transform records
        transformer = SBICardTransformer()

        transformed_cards = transformer.transform(raw_cards)

        # 4. Find or create issuer
        issuer = (
            session.query(Issuer)
            .filter_by(bank_name=ISSUER_NAME)
            .first()
        )

        if not issuer:

            issuer = Issuer(
                bank_name=ISSUER_NAME,
                website_url=ISSUER_WEBSITE,
            )

            session.add(issuer)
            session.flush()

        # 5. Process cards
        for card_data in transformed_cards:

            card_name = card_data.get("card_name")
            official_url = card_data.get("official_url")

            if not card_name or not official_url:
                continue

            # Identify cards using issuer + name.
            # Different SBI cards may share the same URL.
            credit_card = (
                session.query(CreditCard)
                .filter_by(
                    issuer_id=issuer.issuer_id,
                    card_name=card_name,
                )
                .first()
            )

            annual_fee = convert_annual_fee(
                card_data.get("annual_fee")
            )

            card_category = get_card_category(card_data)

            # 6. Create or update credit card
            if credit_card:

                credit_card.official_url = official_url
                credit_card.annual_fee = annual_fee
                credit_card.card_category = card_category

            else:

                credit_card = CreditCard(
                    issuer_id=issuer.issuer_id,
                    card_name=card_name,
                    official_url=official_url,
                    annual_fee=annual_fee,
                    card_category=card_category,
                )

                session.add(credit_card)
                session.flush()

            # 7. Synchronize actual benefit descriptions
            synchronize_benefits(
                session,
                credit_card.card_id,
                get_benefits(card_data),
            )

            records_loaded += 1

            # 8. Generate content hash
            content_hash = generate_content_hash(card_data)

            # 9. Check source history
            latest_history = (
                session.query(SourceHistory)
                .filter_by(
                    entity_id=credit_card.card_id,
                    source_type="CREDIT_CARD",
                )
                .order_by(SourceHistory.source_id.desc())
                .first()
            )

            if latest_history is None:

                print(f"New card detected: {card_name}")

            elif latest_history.content_hash != content_hash:

                print(f"Card information changed: {card_name}")

                latest_history.verification_status = "CHANGED"

            else:

                print(f"No changes detected: {card_name}")

            # 10. Save history only for new or changed records
            if (
                latest_history is None
                or latest_history.content_hash != content_hash
            ):

                session.add(
                    SourceHistory(
                        entity_id=credit_card.card_id,
                        source_url=card_data.get("source_url"),
                        source_type="CREDIT_CARD",
                        extracted_at=get_extracted_at(
                            card_data.get("extracted_at")
                        ),
                        content_hash=content_hash,
                        verification_status="PENDING",
                    )
                )

        # 11. Complete ETL run
        etl_run.status = "SUCCESS"
        etl_run.records_loaded = records_loaded
        etl_run.completed_at = datetime.now(timezone.utc)

        session.commit()

        print("\n========== SBI PIPELINE SUMMARY ==========")
        print(f"Records extracted: {records_extracted}")
        print(f"Records processed: {records_loaded}")
        print("Pipeline status: SUCCESS")

    except Exception as error:

        session.rollback()

        print("\nSBI pipeline failed!")
        print(f"Error: {error}")

        try:

            failed_run = ETLRun(
                status="FAILED",
                records_extracted=records_extracted,
                records_loaded=records_loaded,
                completed_at=datetime.now(timezone.utc),
                error_message=str(error)[:1000],
            )

            session.add(failed_run)
            session.commit()

        except Exception:

            session.rollback()
            print("Could not save failed ETL run.")

    finally:

        session.close()


if __name__ == "__main__":
    run_sbi_pipeline()
