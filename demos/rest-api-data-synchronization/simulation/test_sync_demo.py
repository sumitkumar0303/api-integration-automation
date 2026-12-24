"""Automated tests of the offline reference model, not Power Automate."""
import unittest

from sync_demo import APIError, MockAPI, load_fixtures, normalize, sync


class SyncDemoTests(unittest.TestCase):
    def setUp(self):
        self.pages, self.baseline = load_fixtures()

    def test_baseline(self):
        api = MockAPI(self.pages, self.baseline)
        result = sync(api)
        self.assertEqual(result["status"], "completed_with_exceptions")
        self.assertEqual(result["counts"], {
            "pages_fetched": 2, "records_read": 5, "created": 1, "updated": 1,
            "unchanged": 1, "duplicates": 1, "invalid": 1, "failed": 0, "retries": 0,
        })
        self.assertEqual(len(api.target), 3)
        self.assertEqual(api.find("CUST-1001")[0]["email_address"], "ops@northwind.example")
        self.assertEqual(api.find("CUST-1003")[0]["is_active"], False)
        self.assertNotIn("CUST-1004", {r["external_id"] for r in api.target})

    def test_rerun_does_not_create_or_update_again(self):
        api = MockAPI(self.pages, self.baseline)
        first = sync(api)
        second = sync(api)
        self.assertEqual(second["counts"]["created"], 0)
        self.assertEqual(second["counts"]["updated"], 0)
        self.assertEqual(second["counts"]["unchanged"], 3)
        self.assertEqual(first["target_after"], second["target_after"])

    def test_rate_limit_retry_after_is_recorded(self):
        api = MockAPI(self.pages, self.baseline, {("GET_PAGE", "first"): [APIError(429, 4)]})
        result = sync(api)
        self.assertEqual(result["counts"]["retries"], 1)
        self.assertEqual(result["simulated_retry_delays_seconds"], [4])
        self.assertEqual(result["counts"]["pages_fetched"], 2)

    def test_exhausted_source_retry_ends_incomplete(self):
        api = MockAPI(self.pages, self.baseline, {("GET_PAGE", "page-2"): [APIError(503)] * 3})
        result = sync(api)
        self.assertEqual(result["status"], "failed_incomplete")
        self.assertEqual(result["counts"]["pages_fetched"], 1)
        self.assertEqual(result["counts"]["created"], 1)
        self.assertEqual(result["simulated_retry_delays_seconds"], [1, 2])

    def test_retry_after_above_budget_is_not_retried(self):
        api = MockAPI(self.pages, self.baseline, {("GET_PAGE", "first"): [APIError(429, 61)]})
        result = sync(api)
        self.assertEqual(result["status"], "failed_incomplete")
        self.assertEqual(result["counts"]["retries"], 0)

    def test_failed_write_is_isolated(self):
        api = MockAPI(self.pages, self.baseline, {("POST", "CUST-1002"): [APIError(422)]})
        result = sync(api)
        self.assertEqual(result["counts"]["failed"], 1)
        self.assertEqual(result["counts"]["updated"], 1)
        self.assertEqual(result["counts"]["unchanged"], 1)
        self.assertEqual(result["counts"]["retries"], 0)
        self.assertEqual(len(api.target), 2)

    def test_replay_safe_create_retries(self):
        api = MockAPI(self.pages, self.baseline, {("POST", "CUST-1002"): [APIError(503)]})
        result = sync(api)
        self.assertEqual(result["counts"]["created"], 1)
        self.assertEqual(result["counts"]["retries"], 1)
        self.assertEqual(len(api.find("CUST-1002")), 1)

    def test_create_idempotency_key_replay(self):
        api = MockAPI(self.pages, self.baseline)
        mapped = normalize(self.pages["first"]["items"][1])
        first = api.create(mapped, "create:CUST-1002")
        second = api.create(mapped, "create:CUST-1002")
        self.assertEqual(first, second)
        self.assertEqual(len(api.find("CUST-1002")), 1)

    def test_duplicate_target_match_is_not_written(self):
        api = MockAPI(self.pages, self.baseline + [
            {**self.baseline[0], "id": "TGT-099"}
        ])
        result = sync(api)
        self.assertEqual(result["counts"]["failed"], 1)
        self.assertNotIn(("PATCH", "TGT-001"), api.calls)
        self.assertNotIn(("PATCH", "TGT-099"), api.calls)

    def test_repeated_cursor_stops(self):
        self.pages["page-2"]["next_cursor"] = "page-2"
        result = sync(MockAPI(self.pages, self.baseline))
        self.assertEqual(result["run_failure_reason"], "repeated_cursor")
        self.assertEqual(result["counts"]["pages_fetched"], 2)

    def test_page_cap_stops(self):
        result = sync(MockAPI(self.pages, self.baseline), max_pages=1)
        self.assertEqual(result["run_failure_reason"], "page_limit_exceeded")

    def test_malformed_envelope_stops(self):
        self.pages["first"] = {"items": "invalid", "next_cursor": None}
        result = sync(MockAPI(self.pages, self.baseline))
        self.assertEqual(result["run_failure_reason"], "invalid_source_envelope")
        self.assertEqual(result["counts"]["records_read"], 0)

    def test_authentication_failure_stops(self):
        api = MockAPI(self.pages, self.baseline, {("GET_TARGET", "CUST-1001"): [APIError(401)]})
        result = sync(api)
        self.assertEqual(result["status"], "failed_incomplete")
        self.assertEqual(result["counts"]["records_read"], 1)
        self.assertEqual(result["counts"]["retries"], 0)

    def test_invalid_item_does_not_block_next_item(self):
        self.pages["first"]["items"].insert(0, None)
        result = sync(MockAPI(self.pages, self.baseline))
        self.assertEqual(result["counts"]["invalid"], 2)
        self.assertEqual(result["counts"]["created"], 1)

    def test_audit_events_omit_payload_and_email(self):
        result = sync(MockAPI(self.pages, self.baseline))
        self.assertTrue(all(set(event) <= {"record_number", "outcome", "external_id", "reason"}
                            for event in result["events"]))


if __name__ == "__main__":
    unittest.main()
