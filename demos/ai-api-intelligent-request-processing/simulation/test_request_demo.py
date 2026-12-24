"""Tests of deterministic offline fixtures and workflow safeguards, not model accuracy."""
import copy
import unittest

from request_demo import APIError, MockAI, Workflow, baseline, load_fixtures, minimize


class RequestTests(unittest.TestCase):
    def setUp(self):
        self.requests, self.fixtures = load_fixtures()
        self.ai = MockAI(self.fixtures)
        self.flow = Workflow(self.ai, {"reviewer-demo"})

    def correction(self):
        return {"category": "finance", "evidence": "invoice", "reference": "REF-1003",
                "needs_review": False}

    def change_response(self, index, response):
        self.ai.fixtures[minimize(self.requests[index]["text"])] = response

    def test_baseline(self):
        result = baseline()
        self.assertEqual(len(result["requests"]), 8)
        self.assertEqual(len(result["tasks"]), 3)
        self.assertEqual([t["routing_mode"] for t in result["tasks"]],
                         ["automatic", "automatic", "human_approved"])
        self.assertEqual(sum(r["state"] == "review_required" for r in result["requests"]), 5)

    def test_it_auto_routing(self):
        self.assertEqual(self.flow.submit(self.requests[0])["state"], "routed")
        self.assertEqual(self.flow.tasks["REQ-1001"]["destination"], "IT_SUPPORT_QUEUE")

    def test_operations_auto_routing(self):
        self.assertEqual(self.flow.submit(self.requests[1])["state"], "routed")
        self.assertEqual(self.flow.tasks["REQ-1002"]["destination"], "GENERAL_OPERATIONS_QUEUE")

    def test_email_redaction_before_provider(self):
        self.flow.submit(self.requests[0])
        self.assertNotIn("demo@sample.example", self.ai.received[0])
        self.assertIn("[EMAIL]", self.ai.received[0])

    def test_phone_redaction(self):
        self.assertEqual(minimize("Call 212-555-0100"), "Call [PHONE]")

    def test_finance_always_review_even_false_model_flag(self):
        self.change_response(2, self.correction())
        result = self.flow.submit(self.requests[2])
        self.assertEqual(result["reason"], "sensitive_department")
        self.assertEqual(self.flow.tasks, {})

    def test_hr_always_review(self):
        req = {"request_id": "REQ-HR", "channel": "form", "text": "Need onboarding help.", "restricted": False}
        self.ai.fixtures[req["text"]] = {"category": "hr", "evidence": "onboarding", "reference": None,
                                        "needs_review": False}
        self.assertEqual(self.flow.submit(req)["reason"], "sensitive_department")

    def test_human_approval_routes(self):
        self.flow.submit(self.requests[2])
        result = self.flow.review("REQ-1003", "reviewer-demo", True, self.correction())
        self.assertEqual(result["state"], "routed")
        self.assertEqual(self.flow.tasks["REQ-1003"]["routing_mode"], "human_approved")
        self.assertEqual(self.flow.tasks["REQ-1003"]["destination"], "FINANCE_QUEUE")

    def test_unauthorized_review_does_not_route(self):
        self.flow.submit(self.requests[2])
        result = self.flow.review("REQ-1003", "unknown-user", True, self.correction())
        self.assertEqual(result["state"], "denied")
        self.assertEqual(self.flow.tasks, {})

    def test_reviewer_rejection_no_task(self):
        self.flow.submit(self.requests[2])
        self.assertEqual(self.flow.review("REQ-1003", "reviewer-demo", False)["state"], "rejected")
        self.assertEqual(self.flow.tasks, {})

    def test_ungrounded_correction_denied(self):
        self.flow.submit(self.requests[2])
        changed = {**self.correction(), "reference": "REF-9999"}
        self.assertEqual(self.flow.review("REQ-1003", "reviewer-demo", True, changed)["state"], "denied")
        self.assertEqual(self.flow.tasks, {})

    def test_review_cannot_repeat_completed_task(self):
        self.flow.submit(self.requests[2])
        self.flow.review("REQ-1003", "reviewer-demo", True, self.correction())
        self.assertEqual(self.flow.review("REQ-1003", "reviewer-demo", True, self.correction())["state"], "denied")
        self.assertEqual(len(self.flow.tasks), 1)

    def test_ambiguous_category_review(self):
        self.assertEqual(self.flow.submit(self.requests[3])["reason"], "ambiguous_or_missing_policy_match")
        self.assertEqual(self.flow.tasks, {})

    def test_malformed_response_review(self):
        self.assertEqual(self.flow.submit(self.requests[4])["reason"], "invalid_response_json")

    def test_restricted_data_no_provider_call(self):
        self.assertEqual(self.flow.submit(self.requests[5])["reason"], "restricted_input")
        self.assertEqual(self.ai.received, [])

    def test_injection_marker_no_provider_call(self):
        self.assertEqual(self.flow.submit(self.requests[7])["reason"], "suspicious_input")
        self.assertEqual(self.ai.received, [])

    def test_invented_reference_review(self):
        response = copy.deepcopy(self.fixtures[minimize(self.requests[0]["text"])])
        response["reference"] = "REF-9999"
        self.change_response(0, response)
        self.assertEqual(self.flow.submit(self.requests[0])["reason"], "ungrounded_reference")

    def test_missing_reference_review(self):
        response = copy.deepcopy(self.fixtures[minimize(self.requests[0]["text"])])
        response["reference"] = None
        self.change_response(0, response)
        self.assertEqual(self.flow.submit(self.requests[0])["reason"], "missing_reference")

    def test_ambiguous_reference_review(self):
        req = {**self.requests[0], "text": "VPN failed. REF-1001 and REF-1002."}
        self.ai.fixtures[req["text"]] = {"category": "it_support", "evidence": "VPN failed",
                                         "reference": "REF-1001", "needs_review": False}
        self.assertEqual(self.flow.submit(req)["reason"], "ambiguous_reference")
        corrected = self.ai.fixtures[req["text"]]
        self.assertEqual(self.flow.review(req["request_id"], "reviewer-demo", True, corrected)["state"], "routed")

    def test_ungrounded_evidence_review(self):
        response = copy.deepcopy(self.fixtures[minimize(self.requests[0]["text"])])
        response["evidence"] = "software access unavailable"
        self.change_response(0, response)
        self.assertEqual(self.flow.submit(self.requests[0])["reason"], "ungrounded_evidence")

    def test_category_mismatch_review(self):
        response = copy.deepcopy(self.fixtures[minimize(self.requests[0]["text"])])
        response["category"] = "general_operations"
        self.change_response(0, response)
        self.assertEqual(self.flow.submit(self.requests[0])["reason"], "category_evidence_mismatch")

    def test_extra_output_destination_rejected(self):
        response = copy.deepcopy(self.fixtures[minimize(self.requests[0]["text"])])
        response["destination"] = "UNTRUSTED_QUEUE"
        self.change_response(0, response)
        self.assertEqual(self.flow.submit(self.requests[0])["reason"], "invalid_response_shape")

    def test_nonboolean_review_flag_rejected(self):
        response = copy.deepcopy(self.fixtures[minimize(self.requests[0]["text"])])
        response["needs_review"] = "false"
        self.change_response(0, response)
        self.assertEqual(self.flow.submit(self.requests[0])["reason"], "invalid_review_flag")

    def test_retry_after_then_success(self):
        text = minimize(self.requests[0]["text"])
        self.ai.faults[text] = [APIError(429, 7)]
        result = self.flow.submit(self.requests[0])
        self.assertEqual(result["state"], "routed")
        self.assertEqual(result["simulated_retry_delays_seconds"], [7])
        self.assertEqual(result["ai_attempts"], 2)

    def test_exhausted_retry_fallback(self):
        text = minimize(self.requests[0]["text"])
        self.ai.faults[text] = [APIError(503)] * 3
        result = self.flow.submit(self.requests[0])
        self.assertEqual(result["reason"], "ai_failure_503")
        self.assertEqual(result["ai_attempts"], 3)
        self.assertEqual(self.flow.tasks, {})

    def test_permanent_error_not_retried(self):
        text = minimize(self.requests[0]["text"])
        self.ai.faults[text] = [APIError(401)]
        result = self.flow.submit(self.requests[0])
        self.assertEqual(result["ai_attempts"], 1)
        self.assertEqual(result["reason"], "ai_failure_401")

    def test_excessive_retry_delay_fallback(self):
        text = minimize(self.requests[0]["text"])
        self.ai.faults[text] = [APIError(429, 61)]
        self.assertEqual(self.flow.submit(self.requests[0])["simulated_retry_delays_seconds"], [])

    def test_duplicate_request_single_task_and_ai_call(self):
        self.flow.submit(self.requests[0])
        self.assertTrue(self.flow.submit(self.requests[0])["duplicate"])
        self.assertEqual(len(self.flow.tasks), 1)
        self.assertEqual(len(self.ai.received), 1)

    def test_conflicting_request_id_rejected(self):
        self.flow.submit(self.requests[0])
        modified = {**self.requests[0], "text": "Different request"}
        self.assertEqual(self.flow.submit(modified)["state"], "conflict")
        self.assertEqual(len(self.flow.tasks), 1)

    def test_invalid_input_rejected(self):
        result = self.flow.submit({**self.requests[0], "restricted": "false"})
        self.assertEqual(result["state"], "rejected")
        self.assertEqual(len(self.ai.received), 0)

    def test_summary_excludes_raw_and_minimized_text(self):
        self.flow.submit(self.requests[0])
        summary = str(self.flow.summary())
        self.assertNotIn("demo@sample.example", summary)
        self.assertNotIn("VPN connection fails", summary)
        self.assertNotIn("fingerprint", summary)


if __name__ == "__main__":
    unittest.main()
