import unittest
from pipeline.enrichment import enrich
from pipeline.evidence import parse


class EvidenceTests(unittest.TestCase):
    def test_conditional_fee_and_threshold(self):
        lines=["Annual fee (waived if annual spends exceed INR 200000)", "INR999"]
        payload,_=parse(lines)
        self.assertEqual(enrich(payload,lines,"https://example.org/card"),[])
        self.assertEqual(payload["annual_fee"],999)

    def test_explicit_free(self):
        lines=["Business Max is a lifetime free business credit card with no joining and annual fees."]
        payload,_=parse(lines)
        enrich(payload,lines,"https://example.org/card")
        self.assertEqual((payload["joining_fee"],payload["annual_fee"]),(0,0))

    def test_income_bands_and_capped_points(self):
        lines=["A salaried individual with a monthly income of ₹20,000",
               "Self-employed individual with an annual income of ₹2,40,000",
               "Earn up to 8 reward points on every Rs. 150 spent"]
        payload,_=parse(lines)
        enrich(payload,lines,"https://example.org/card")
        self.assertEqual(payload["eligibility_rules"][0]["minimum_monthly_salary"],20000)
        self.assertEqual(payload["eligibility_rules"][1]["minimum_annual_income"],240000)
        self.assertTrue(payload["rewards"][0]["rate_is_maximum"])

    def test_pdf_cashback_currency_glyph(self):
        from extractors.catalog_rules import sbi_cashback_table
        rules=sbi_cashback_table(["Online 5% "+chr(96)+"2,000","Offline","(POS at Merchant Outlets)","1%",chr(96)+"2,000"],"https://example.org/terms.pdf")
        self.assertEqual([(r["reward_rate"],r["statement_cycle_cap"]) for r in rules],[(5,2000),(1,2000)])

    def test_shared_joining_renewal_fee(self):
        lines=["Joining/Renewal Membership Fee – ₹10,000/- plus Applicable Taxes"]
        payload,_=parse(lines)
        enrich(payload,lines,"https://www.hdfc.bank.in/test")
        self.assertEqual((payload["joining_fee"],payload["annual_fee"]),(10000,10000))
