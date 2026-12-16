import os
import tempfile
import unittest
from pathlib import Path
from pipeline.catalog import Store, execute, now, review
from pipeline.evidence import parse


class CatalogTests(unittest.TestCase):
    def test_validation(self):
        p, issues = parse(["Annual fee: INR 250", "Renewal fee: INR 300",
                           "Minimum monthly salary: INR -2", "102% cashback on travel"])
        self.assertEqual(set(issues), {"conflicting annual_fee", "negative salary or fee","invalid cashback percentage"})
        self.assertIsNone(p["minimum_monthly_salary"])
        self.assertEqual(p["annual_fee"], 250)

    def test_incremental_and_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(None if os.getenv("TEST_POSTGRES") else ":memory:")
            source = dict(card_name="Fixture Credit Card",issuer="Fixture",source_url="https://example.org/fixture",
                          observed_at=now(),evidence=["Annual fee: INR 200"])
            def run():
                return execute(store,[source],Path(tmp),True)["counts"]
            self.assertEqual(run(), {"inserted":1})
            self.assertEqual(run(), {"unchanged":1})
            source["evidence"]=["Annual fee: INR 500"]
            self.assertEqual(run(), {"flagged":1})
            self.assertEqual(store.export()[0]["annual_fee"],200)
            observation = store.sql("SELECT observation_id FROM card_history WHERE verification_status='flagged'").fetchone()[0]
            review(store,observation,"approve")
            self.assertEqual(store.export()[0]["annual_fee"],500)
            self.assertEqual(store.export()[0]["version"],2)
            store.db.close()
