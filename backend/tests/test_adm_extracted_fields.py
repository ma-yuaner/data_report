import unittest

from data_report_api.services.adm_parsing.contract import template, validate
from data_report_api.services.adm_parsing.recheck import prepare


class AdmExtractedFieldsTest(unittest.TestCase):
    def test_fields_survive_missing_formal_amount_and_unrelated_quote(self):
        segments = [{"id": "page", "text": "Reference ABC-123\nTax subtotal HKD 35"}]
        candidate = template()
        candidate["extractedFields"] = [
            {"name": "参考编号", "value": "ABC-123", "segmentId": "page", "quote": "Tax subtotal HKD 35"},
            {"name": "备注", "value": "需要复核", "segmentId": "page", "quote": "Reference ABC-123"},
        ]

        result, _ = prepare(candidate, segments)

        self.assertEqual(result["extractedFields"], [
            {"name": "参考编号", "value": "ABC-123", "segmentId": "page"},
            {"name": "备注", "value": "需要复核"},
        ])
        self.assertTrue(any(issue["code"] == "REQUIRED_FIELD" and issue["path"] == "/adm/amount"
                            for issue in validate(result, segments)))

    def test_tax_is_visible_but_rejected_as_formal_total(self):
        for quote, source in (
            ("Total Tax: HKD 35", "Total Tax: HKD 35"),
            ("Total: HKD 35", "ISO Tax Code   Tax Amount\nXT HKD 35\nTotal: HKD 35"),
        ):
            with self.subTest(quote=quote):
                segments = [{"id": "page", "text": source}]
                candidate = template()
                candidate["adm"].update(amount="35", currency="HKD")
                candidate["evidence"] = [{"path": "/adm/amount", "segmentId": "page", "quote": quote}]
                candidate["extractedFields"] = [
                    {"name": "税费小计", "value": "HKD 35", "segmentId": "page", "quote": quote},
                ]

                result, _ = prepare(candidate, segments)

                self.assertEqual(result["extractedFields"], candidate["extractedFields"])
                self.assertTrue(any(issue["code"] == "ADM_AMOUNT_ROLE" for issue in validate(result, segments)))
