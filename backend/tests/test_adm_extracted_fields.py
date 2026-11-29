import unittest

from data_report_api.services.adm_parsing.contract import LINE_FIELDS, template, validate
from data_report_api.services.adm_parsing.recheck import prepare


class AdmExtractedFieldsTest(unittest.TestCase):
    def test_related_ticket_evidence_rebind_requires_unambiguous_ownership(self):
        number = "1234567890123"
        label_only = "Related Document Number\nRTDN Issue Date"
        segment = {"id": "page", "text": f"{number}\n{label_only}"}
        path = "/lines/0/ticketNumber"

        def line(ticket, **fields):
            return dict(dict.fromkeys(LINE_FIELDS), lineId="L1", ticketNumber=ticket,
                        ticketType="unknown", amountPurpose="other", pnrs=[], airlinePnrs=[], gdsPnrs=[], **fields)

        for case, lines, segments, can_rebind in (
            ("single related number", [line(number)], [segment], True),
            ("wrong ticket", [line("1234567890124")], [segment], False),
            ("multiple details", [line(number), line(None)], [segment], False),
            ("transaction ownership unproven", [line(number, pcc="OFF1")], [segment], False),
            ("source segment differs", [line(number)], [
                {"id": "page", "text": label_only},
                {"id": "other", "text": f"{number}\n{label_only}"},
            ], False),
            ("multiple possible source locations", [line(number)], [segment, dict(segment, id="other")], False),
        ):
            with self.subTest(case=case):
                candidate = template()
                candidate["lines"] = lines
                candidate["evidence"] = [{"path": path, "segmentId": "page", "quote": label_only}]
                result, adjustments = prepare(candidate, segments)
                errors = {(issue["code"], issue["path"]) for issue in validate(result, segments)}

                self.assertEqual(candidate["evidence"][0]["quote"], label_only)
                self.assertEqual(result["lines"], lines)
                self.assertEqual(result["evidence"][0]["quote"],
                                 f"{number}\nRelated Document Number" if can_rebind else label_only)
                self.assertEqual(("TRANSACTION_EVIDENCE", path) not in errors, can_rebind)
                self.assertEqual(any(item["code"] == "RELATED_TICKET_EVIDENCE_REBOUND" for item in adjustments),
                                 can_rebind)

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
