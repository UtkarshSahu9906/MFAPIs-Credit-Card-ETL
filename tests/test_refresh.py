import os
import unittest
from uuid import uuid4
from pipeline.catalog import Store, review
from pipeline.evidence import parse


class RefreshTests(unittest.TestCase):
    def setUp(self):
        self.store = Store(None if os.getenv("TEST_POSTGRES") else ":memory:")
        self.addCleanup(self.store.db.close)
        self.source = dict(issuer="Test",card_name=str(uuid4()),source_url="https://example.org/"+str(uuid4()))

    def observe(self, day, *lines):
        payload, issues = parse(lines)
        return self.store.observe(self.source,payload,issues,"hash"+str(day),"html",f"2026-12-{day:02}T00:00:00+00:00")

    def pending(self):
        return self.store.sql("SELECT observation_id FROM card_history WHERE verification_status='flagged' AND source_url=?", (self.source["source_url"],)).fetchall()

    def card(self):
        return next(c for c in self.store.export() if c["card_name"]==self.source["card_name"])

    def test_weekly(self):
        self.observe(1,"Annual fee: INR 200")
        for day in (2,3,4):
            self.observe(day,"Annual fee: INR 500")
        self.assertEqual(len(self.pending()),1)
        card = self.card()
        self.assertTrue(card["pending_review"])
        self.assertEqual(str(card["last_fetched_at"])[:10],"2026-12-04")
        self.assertEqual(str(card["last_verified_at"])[:10],"2026-12-01")
        first = self.pending()[0][0]
        self.observe(5,"Annual fee: INR 600","Merchant offer: new")
        self.assertEqual(self.card()["merchant_offers"][0]["description"],"Merchant offer: new")
        with self.assertRaises(ValueError):
            review(self.store,first,"approve")
        self.observe(6,"Annual fee: INR 600","Merchant offer: revised")
        review(self.store,self.pending()[0][0],"approve")
        self.assertEqual(self.card()["annual_fee"],600)
        self.assertFalse(self.card()["pending_review"])
        self.assertEqual(self.observe(7,"Annual fee: INR 600","Merchant offer: another"),"updated")

    def test_first_conflict(self):
        self.observe(1,"Annual fee: INR 200","Annual fee: INR 500")
        observation = self.pending()[0][0]
        with self.assertRaises(ValueError):
            review(self.store,observation,"approve",{"annual_fee":700})
        review(self.store,observation,"approve",{"annual_fee":500})
        self.assertEqual(self.card()["annual_fee"],500)

    def test_separator(self):
        self.assertFalse(parse(["Joining Fee - 500"])[1])
        self.assertIn("negative salary or fee",parse(["Joining Fee: -500"])[1])

    def test_fixture_is_excluded_from_live_export(self):
        payload, issues = parse(["Annual fee: INR 200"])
        self.store.observe(self.source,payload,issues,"fixture","mapped_excerpt","2026-12-01T00:00:00+00:00")
        ids = [row["card_name"] for row in self.store.export(live_only=True)]
        self.assertNotIn(self.source["card_name"],ids)
        self.observe(2,"Annual fee: INR 200")
        self.assertIn(self.source["card_name"],[row["card_name"] for row in self.store.export(live_only=True)])
