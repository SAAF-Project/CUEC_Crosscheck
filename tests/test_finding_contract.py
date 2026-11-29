"""Canonical contract and end-to-end rejection tests; synthetic data only."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from test_cuec_crosscheck import agent, FakeModel, INVENTORY, crosscheck_answer, run_agent
import finding_contract as contract


def finding():
    return {"id": "F-01", "title": "Access review gap", "risk_rating": "High",
            "observation": "UEC-01 has no matching organizational control.",
            "recommendation": "Define and perform the access review.",
            "evidence_references": ["UEC-01"], "status": "Open", "ai_assisted": True}


class FindingContractTests(unittest.TestCase):
    def test_valid_complete_finding_and_optional_fields(self):
        value = finding()
        value.update(control_objective="SOC 2", root_cause="Synthetic cause", impact="Synthetic impact",
                     management_response="Draft response", target_date="2028-02-29", owner="Reviewer")
        self.assertEqual(contract.validate_findings([value]), [])
        provenance = json.loads(contract.SCHEMA_PATH.with_name("finding-schema.provenance.json").read_text())
        self.assertEqual(hashlib.sha256(contract.SCHEMA_PATH.read_bytes()).hexdigest(), provenance["sha256"])

    def test_each_required_field_and_unknown_fields_are_checked(self):
        for key in contract.load_schema()["required"]:
            value = finding()
            del value[key]
            with self.subTest(missing=key):
                self.assertTrue(contract.validate_findings([value]))
        self.assertTrue(contract.validate_findings([dict(finding(), hidden_instruction="do something")]))

    def test_every_declared_field_type_is_checked(self):
        for key, schema in contract.load_schema()["properties"].items():
            wrong = {"type": "object"} if schema["type"] != "object" else []
            with self.subTest(field=key):
                self.assertTrue(contract.validate_findings([dict(finding(), **{key: wrong})]))

    def test_limits_identifiers_enums_dates_and_array_items(self):
        for changed in ({"id": "not-an-id"}, {"title": "x" * 101}, {"risk_rating": "Critical"},
                        {"status": "Approved"}, {"target_date": "2027-02-29"},
                        {"target_date": "20280101"}, {"target_date": "2028-01-01T00:00:00Z"},
                        {"evidence_references": [7]}, {"ai_assisted": 1}, {"title": "  "},
                        {"observation": ""}, {"recommendation": "\n"}):
            with self.subTest(changed=changed):
                self.assertTrue(contract.validate_findings([dict(finding(), **changed)]))

    def test_non_objects_and_non_array_do_not_pass(self):
        for rows in ([None], ["text"], {}, "text"):
            self.assertTrue(contract.validate_findings(rows))

    def test_unknown_schema_vocabulary_is_not_ignored(self):
        schema = copy.deepcopy(contract.load_schema())
        schema["anyOf"] = [{}]
        with self.assertRaises(contract.ContractError):
            contract._check_profile(schema)

    def test_missing_or_altered_contract_invalidates_before_model_call(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "schema.json"
            for payload in (None, b"{}"):
                if payload is not None:
                    path.write_bytes(payload)
                with mock.patch.object(contract, "SCHEMA_PATH", path):
                    model = FakeModel(INVENTORY, crosscheck_answer())
                    code, out, requests = run_agent(model)
                self.assertEqual(code, 2)
                self.assertEqual(requests, [])
                self.assertEqual(json.loads((out / "gap_findings.json").read_text()), [])
                self.assertEqual(json.loads((out / "run_metadata.json").read_text())["status"], "Incomplete")

    def test_invalid_findings_cannot_be_exported_as_usable(self):
        rows = json.loads(crosscheck_answer().split("\n")[1])
        rows[0].update(match_status="No match", org_control_ref=None, org_control_description=None)
        for changed in ({"title": None}, {"observation": []}, {"recommendation": 12},
                        {"target_date": "2027-02-29"}, {"unknown": True}):
            with self.subTest(changed=changed):
                code, out, _ = run_agent(FakeModel(INVENTORY, crosscheck_answer(rows, findings=[dict(finding(), **changed)])))
                self.assertEqual(code, 2)
                self.assertEqual(json.loads((out / "gap_findings.json").read_text()), [])
        code, out, _ = run_agent(FakeModel(INVENTORY, crosscheck_answer(rows, findings=[finding()])))
        self.assertEqual(code, 0)
        self.assertEqual(contract.validate_findings(json.loads((out / "gap_findings.json").read_text())), [])
        self.assertEqual(json.loads((out / "run_metadata.json").read_text())["finding_schema_sha256"], contract.SCHEMA_SHA256)

    def test_duplicate_json_keys_make_the_answer_ambiguous(self):
        raw = 'GAP_FINDINGS\n[{"risk_rating":"Low","risk_rating":"High"}]'
        self.assertIsNone(agent._extract_json_block(raw, "GAP_FINDINGS"))
        for constant in ("NaN", "Infinity", "-Infinity"):
            with self.subTest(constant=constant):
                self.assertIsNone(agent._extract_json_block("GAP_FINDINGS\n[{\"id\":" + constant + "}]", "GAP_FINDINGS"))


if __name__ == "__main__":
    unittest.main()
