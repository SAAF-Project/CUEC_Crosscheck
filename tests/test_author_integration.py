"""Late author-review compatibility and complete model replies; no provider calls."""
import csv
import json
import types
import unittest

from test_cuec_crosscheck import agent, FakeModel, INVENTORY, crosscheck_answer, run_agent, _vendor_file


class AuthorIntegrationTests(unittest.TestCase):
    def test_short_table_control_excludes_later_cells(self):
        vendor = "| UEC-07 | Review user access quarterly. | Customer |\n| UEC-08 | Report incidents promptly. | Customer |"
        good = [{"cuec_id": "UEC-07", "cuec_description": "Review user access quarterly."}]
        self.assertEqual(agent.verify_descriptions(good, vendor), [])
        for text in ("user access", "Customer", "Report incidents promptly."):
            self.assertTrue(agent.verify_descriptions([dict(good[0], cuec_description=text)], vendor))

    def test_two_distinct_alias_headings_do_not_silently_collapse(self):
        vendor = "CUEC-03: Review user access quarterly.\nUEC-03: Report incidents promptly."
        rows = json.loads(crosscheck_answer().split("\n")[1])[:1]
        rows[0].update(cuec_id="UEC-03", cuec_description="Review user access quarterly.")
        code, out, _ = run_agent(FakeModel('["UEC-03"]', crosscheck_answer(rows)), vendor=_vendor_file(vendor))
        self.assertEqual(code, 2)
        self.assertIn("ambiguous", json.dumps(json.loads((out / "run_metadata.json").read_text())))
        self.assertEqual(json.loads((out / "gap_findings.json").read_text()), [])

    def test_split_text_blocks_are_joined_in_order_for_both_stages(self):
        model = FakeModel(INVENTORY, crosscheck_answer())
        for answer in model.answers:
            text = answer.content[0].text
            answer.content = [types.SimpleNamespace(type="text", text=text[:19]),
                              types.SimpleNamespace(type="text", text=text[19:])]
        self.assertEqual(run_agent(model)[0], 0)

    def test_non_normal_or_mixed_content_never_becomes_a_conclusion(self):
        for stage in (0, 1):
            for malformed in ("tool", "trailing", "second_json", "missing_type", "empty", "stop_sequence", "max_tokens"):
                with self.subTest(stage=stage, malformed=malformed):
                    model = FakeModel(INVENTORY, crosscheck_answer())
                    answer = model.answers[stage]
                    if malformed == "tool":
                        answer.content.append(types.SimpleNamespace(type="tool_use", name="synthetic"))
                    elif malformed in ("trailing", "second_json"):
                        answer.content.append(types.SimpleNamespace(type="text", text=" extra text" if malformed == "trailing" else "[]"))
                    elif malformed == "missing_type":
                        answer.content[0] = types.SimpleNamespace(text=answer.content[0].text)
                    elif malformed == "empty":
                        answer.content = []
                    else:
                        answer.stop_reason = malformed
                    code, out, _ = run_agent(model)
                    self.assertEqual(code, 2)
                    self.assertEqual(json.loads((out / "gap_findings.json").read_text()), [])
                    self.assertEqual(json.loads((out / "run_metadata.json").read_text())["status"], "Incomplete")

    def test_model_supplied_source_text_is_replaced_with_actual_source(self):
        rows = json.loads(crosscheck_answer().split("\n")[1])
        rows[0]["org_control_text"] = "Invented source text supplied by the model"
        code, out, _ = run_agent(FakeModel(INVENTORY, crosscheck_answer(rows)))
        self.assertEqual(code, 0)
        with (out / "cuec_matches.csv").open() as handle:
            first = next(csv.DictReader(handle))
        self.assertNotIn("Invented source text", first["org_control_text"])
        self.assertIn("reviewed quarterly by the system owner", first["org_control_text"])


if __name__ == "__main__":
    unittest.main()
