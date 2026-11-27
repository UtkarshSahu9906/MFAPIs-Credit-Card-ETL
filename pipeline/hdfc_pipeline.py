import hashlib
import json
from datetime import datetime, timezone

from config.database import SessionLocal
from models import Benefit, CreditCard, ETLRun, Issuer, Reward, SourceHistory
from transformers.card_transformer import CardTransformer

RAW_FILE = "data/raw/hdfc_credit_cards.json"


def get_extracted_at(value):
    if not value:
        return datetime.now(timezone.utc)

    extracted_at = datetime.fromisoformat(value)

    if extracted_at.tzinfo is None:
        extracted_at = extracted_at.replace(tzinfo=timezone.utc)

    return extracted_at


def generate_content_hash(card):
    important_fields = [
        "issuer_name",
        "card_name",
        "description",
        "image_url",
        "card_category",
        "features",
        "cashback_categories",
        "benefits",
        "product_url",
        "application_url",
    ]

    relevant_data = {field: card.get(field) for field in important_fields}

    card_json = json.dumps(relevant_data, sort_keys=True, ensure_ascii=False)

    return hashlib.sha256(card_json.encode("utf-8")).hexdigest()


def synchronize_benefits(session, card_id, benefits):
    existing_benefits = session.query(Benefit).filter_by(card_id=card_id).all()

    existing_map = {
        benefit.benefit_description: benefit for benefit in existing_benefits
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


def synchronize_rewards(session, card_id, categories):
    existing_rewards = (
        session.query(Reward).filter_by(card_id=card_id, reward_type="CASHBACK").all()
    )

    existing_map = {reward.spend_category: reward for reward in existing_rewards}

    new_categories = set(categories)

    for category in new_categories:
        if category not in existing_map:
            session.add(
                Reward(
                    card_id=card_id,
                    spend_category=category,
                    reward_type="CASHBACK",
                )
            )

    for category, reward in existing_map.items():
        if category not in new_categories:
            session.delete(reward)


def run_hdfc_pipeline():
    session = SessionLocal()

    records_loaded = 0
    records_extracted = 0

    try:
        # 1. Read raw JSON
        with open(RAW_FILE, "r", encoding="utf-8") as file:
            raw_cards = json.load(file)

        records_extracted = len(raw_cards)

        # 2. Create ETL run
        etl_run = ETLRun(
            status="RUNNING", records_extracted=records_extracted, records_loaded=0
        )

        session.add(etl_run)
        session.flush()

        # 3. Initialize transformer
        transformer = CardTransformer()

        # 4. Find or create issuer
        issuer = session.query(Issuer).filter_by(bank_name="HDFC Bank").first()

        if not issuer:
            issuer = Issuer(
                bank_name="HDFC Bank", website_url=raw_cards[0]["source_url"]
            )

            session.add(issuer)
            session.flush()

        # 5. Process each card
        for raw_card in raw_cards:
            card_data = transformer.transform_card(raw_card)

            if not card_data.get("card_name") or not card_data.get("product_url"):
                continue

            credit_card = (
                session.query(CreditCard)
                .filter_by(
                    issuer_id=issuer.issuer_id, official_url=card_data["product_url"]
                )
                .first()
            )

            if credit_card:
                credit_card.card_name = card_data["card_name"]
                credit_card.card_category = card_data.get("card_category")

            else:
                credit_card = CreditCard(
                    issuer_id=issuer.issuer_id,
                    card_name=card_data["card_name"],
                    card_category=card_data.get("card_category"),
                    official_url=card_data["product_url"],
                )

                session.add(credit_card)
                session.flush()

            # 6. Synchronize benefits
            synchronize_benefits(
                session, credit_card.card_id, card_data.get("benefits", [])
            )

            # 7. Synchronize cashback rewards
            synchronize_rewards(
                session, credit_card.card_id, card_data.get("cashback_categories", [])
            )

            # 8. Count successfully processed cards
            records_loaded += 1

            # 9. Detect changes
            content_hash = generate_content_hash(card_data)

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
                print(f"New card detected: {credit_card.card_name}")

            elif latest_history.content_hash != content_hash:
                print(f"Card information changed: {credit_card.card_name}")

                latest_history.verification_status = "CHANGED"

                credit_card.card_name = card_data["card_name"]
                credit_card.card_category = card_data.get("card_category")

            else:
                print(f"No changes detected: {credit_card.card_name}")

            # 10. Store source history only when content changes
            if latest_history is None or latest_history.content_hash != content_hash:
                session.add(
                    SourceHistory(
                        entity_id=credit_card.card_id,
                        source_url=card_data["source_url"],
                        source_type="CREDIT_CARD",
                        extracted_at=get_extracted_at(card_data.get("extracted_at")),
                        content_hash=content_hash,
                        verification_status="PENDING",
                    )
                )

        # 11. Complete ETL run
        etl_run.status = "SUCCESS"
        etl_run.records_loaded = records_loaded
        etl_run.completed_at = datetime.now(timezone.utc)

        session.commit()

        print("\n========== HDFC PIPELINE SUMMARY ==========")
        print(f"Records extracted: {records_extracted}")
        print(f"Records processed: {records_loaded}")
        print("Pipeline status: SUCCESS")

    except Exception as error:
        session.rollback()

        print("\nHDFC pipeline failed!")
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
    run_hdfc_pipeline()
