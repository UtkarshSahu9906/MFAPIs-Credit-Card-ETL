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
