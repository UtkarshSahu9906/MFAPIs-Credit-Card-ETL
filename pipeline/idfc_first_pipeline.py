import hashlib
import json
from datetime import datetime, timezone

from config.database import SessionLocal
from models import CreditCard, ETLRun, Issuer, SourceHistory
from transformers.idfc_first_card_transformer import (
    IDFCFirstCardTransformer,
)


VALIDATED_FILE = (
    "data/processed/idfc_first_credit_cards_validated.json"
)

ISSUER_NAME = "IDFC FIRST Bank"
ISSUER_WEBSITE = "https://www.idfcfirst.bank.in/"


def get_extracted_at(value):

    if not value:
        return datetime.now(timezone.utc)

    extracted_at = datetime.fromisoformat(value)

    if extracted_at.tzinfo is None:
        extracted_at = extracted_at.replace(
            tzinfo=timezone.utc
        )

    return extracted_at


def generate_content_hash(card):

    # Exclude extracted_at because it changes on every extraction.
    relevant_data = {
        key: value
        for key, value in card.items()
        if key not in ("extracted_at",)
    }

    card_json = json.dumps(
        relevant_data,
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    )

    return hashlib.sha256(
        card_json.encode("utf-8")
    ).hexdigest()


def run_idfc_first_pipeline():

    session = SessionLocal()

    records_extracted = 0
    records_loaded = 0

    try:

        # 1. Read validated JSON records
        with open(
            VALIDATED_FILE,
            "r",
            encoding="utf-8",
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
        transformer = IDFCFirstCardTransformer()

        transformed_cards = transformer.transform(
            raw_cards
        )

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
                print(
                    f"Skipping incomplete record: {card_name}"
                )
                continue

            # Identify cards using issuer + card name.
            credit_card = (
                session.query(CreditCard)
                .filter_by(
                    issuer_id=issuer.issuer_id,
                    card_name=card_name,
                )
                .first()
            )

            # 6. Create or update credit card
            if credit_card:

                credit_card.official_url = official_url

            else:

                credit_card = CreditCard(
                    issuer_id=issuer.issuer_id,
                    card_name=card_name,
                    official_url=official_url,
                )

                session.add(credit_card)
                session.flush()

            # 7. Generate content hash
            content_hash = generate_content_hash(
                card_data
            )

            # 8. Check source history
            latest_history = (
                session.query(SourceHistory)
                .filter_by(
                    entity_id=credit_card.card_id,
                    source_type="CREDIT_CARD",
                )
                .order_by(
                    SourceHistory.source_id.desc()
                )
                .first()
            )

            if latest_history is None:

                print(f"New card detected: {card_name}")

            elif latest_history.content_hash != content_hash:

                print(
                    f"Card information changed: {card_name}"
                )

                latest_history.verification_status = (
                    "CHANGED"
                )

            else:

                print(
                    f"No changes detected: {card_name}"
                )

            # 9. Save history only for new or changed records
            if (
                latest_history is None
                or latest_history.content_hash != content_hash
            ):

                session.add(
                    SourceHistory(
                        entity_id=credit_card.card_id,
                        source_url=(
                            card_data.get("source_url")
                            or official_url
                        ),
                        source_type="CREDIT_CARD",
                        extracted_at=get_extracted_at(
                            card_data.get("extracted_at")
                        ),
                        content_hash=content_hash,
                        verification_status="PENDING",
                    )
                )

            records_loaded += 1

        # 10. Complete ETL run
        etl_run.status = "SUCCESS"
        etl_run.records_loaded = records_loaded
        etl_run.completed_at = datetime.now(timezone.utc)

        session.commit()

        print(
            "\n========== IDFC FIRST PIPELINE SUMMARY =========="
        )
        print(f"Records extracted: {records_extracted}")
        print(f"Records processed: {records_loaded}")
        print("Pipeline status: SUCCESS")

    except Exception as error:

        session.rollback()

        print("\nIDFC FIRST pipeline failed!")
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
    run_idfc_first_pipeline()
