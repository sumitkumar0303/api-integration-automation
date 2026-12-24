"""Offline reference simulation tests; no external service is called."""
import copy
import unittest

from webhook_demo import (APIError, DEMO_NOW, MAX_BODY, MockDownstream, Workflow,
                          baseline, encode, load_events, sign)


class WebhookTests(unittest.TestCase):
    def setUp(self):
        self.secret = b"fictional-test-key-only"
        self.ts = str(DEMO_NOW)
        self.events = load_events()
        self.flow = Workflow(self.secret)

    def send(self, event, timestamp=None, now=DEMO_NOW):
        ts = self.ts if timestamp is None else timestamp
        body = encode(event)
        return self.flow.receive(body, ts, sign(self.secret, ts, body), now)

    def test_baseline(self):
        result = baseline()
        self.assertEqual([r["status"] for r in result["receipts"]], [202, 202, 202, 200, 401])
        self.assertEqual([e["route"] for e in result["events"].values()],
                         ["paid", "pending", "manual_review"])
        self.assertEqual(len(result["downstream_effects"]), 6)
        self.assertTrue(all(e["state"] == "completed" for e in result["events"].values()))

    def test_valid_paid_order(self):
        self.assertEqual(self.send(self.events[0])["status"], 202)
        self.assertEqual(self.flow.process("EVT-001"), "completed")
        self.assertEqual(list(self.flow.downstream.effects), [
            "order:ORD-2001:fulfillment", "order:ORD-2001:status", "order:ORD-2001:notification"])

    def test_pending_never_fulfills(self):
        self.send(self.events[1])
        self.flow.process("EVT-002")
        self.assertEqual(list(self.flow.downstream.effects), ["order:ORD-2002:status", "order:ORD-2002:follow_up"])

    def test_inconsistent_total_review(self):
        self.send(self.events[2])
        self.flow.process("EVT-003")
        self.assertEqual(self.flow.events["EVT-003"]["route"], "manual_review")
        self.assertEqual(list(self.flow.downstream.effects), ["event:EVT-003:review"])

    def test_exact_delivery_duplicate_no_second_work(self):
        ev = self.events[0]
        self.send(ev)
        self.assertEqual(self.send(ev)["status"], 200)
        self.flow.process("EVT-001")
        self.flow.process("EVT-001")
        self.assertEqual(len(self.flow.events), 1)
        self.assertEqual(len(self.flow.downstream.calls), 3)

    def test_same_event_id_different_body_conflict(self):
        ev = self.events[0]
        self.send(ev)
        changed = copy.deepcopy(ev)
        changed["order"]["total_minor"] += 1
        self.assertEqual(self.send(changed)["status"], 409)
        self.assertEqual(self.flow.events["EVT-001"]["event"], ev)

    def test_same_order_different_event_skips(self):
        ev = self.events[0]
        self.send(ev)
        self.flow.process("EVT-001")
        changed = {**ev, "event_id": "EVT-004"}
        self.send(changed)
        self.flow.process("EVT-004")
        self.assertEqual(self.flow.events["EVT-004"]["route"], "duplicate_order")
        self.assertEqual(len(self.flow.downstream.effects), 3)

    def test_conflicting_order_snapshot_review(self):
        ev = self.events[0]
        self.send(ev)
        self.flow.process("EVT-001")
        changed = copy.deepcopy(ev)
        changed["event_id"] = "EVT-004"
        changed["order"]["payment_status"] = "pending"
        self.send(changed)
        self.flow.process("EVT-004")
        self.assertEqual(self.flow.events["EVT-004"]["route"], "manual_review")
        self.assertIn("event:EVT-004:review", self.flow.downstream.effects)

    def test_tampered_payload_rejected(self):
        body = encode(self.events[0])
        sig = sign(self.secret, self.ts, body)
        self.assertEqual(self.flow.receive(body + b" ", self.ts, sig, DEMO_NOW)["status"], 401)
        self.assertEqual(self.flow.events, {})

    def test_wrong_secret_rejected(self):
        body = encode(self.events[0])
        self.assertEqual(self.flow.receive(body, self.ts, sign(b"wrong", self.ts, body), DEMO_NOW)["status"], 401)

    def test_stale_and_future_signatures_rejected(self):
        for ts in (str(DEMO_NOW - 301), str(DEMO_NOW + 301)):
            self.assertEqual(self.send(self.events[0], timestamp=ts)["status"], 401)

    def test_invalid_or_duplicate_json_rejected(self):
        for body in (b"{", b'{"event_id":"A","event_id":"B"}', b'{"x":NaN}'):
            self.assertEqual(self.flow.receive(body, self.ts, sign(self.secret, self.ts, body), DEMO_NOW)["status"], 400)

    def test_unsupported_event_type(self):
        evt = {**self.events[0], "event_type": "order.updated"}
        self.assertEqual(self.send(evt)["status"], 422)

    def test_missing_id_rejected(self):
        evt = copy.deepcopy(self.events[0])
        del evt["event_id"]
        self.assertEqual(self.send(evt)["status"], 400)

    def test_missing_order_goes_to_review(self):
        evt = {"event_id": "EVT-X", "event_type": "order.created"}
        self.assertEqual(self.send(evt)["status"], 202)
        self.flow.process("EVT-X")
        self.assertEqual(self.flow.events["EVT-X"]["route"], "manual_review")

    def test_oversized_body_rejected(self):
        body = b"x" * (MAX_BODY + 1)
        self.assertEqual(self.flow.receive(body, self.ts, sign(self.secret, self.ts, body), DEMO_NOW)["status"], 413)

    def test_retry_after_respected(self):
        ds = MockDownstream(faults={"order:ORD-2001:fulfillment": [APIError(429, 7)]})
        self.flow = Workflow(self.secret, ds)
        self.send(self.events[0])
        self.assertEqual(self.flow.process("EVT-001"), "completed")
        self.assertEqual(self.flow.retry_delays, [7])
        self.assertEqual(len(ds.effects), 3)

    def test_excessive_retry_after_defers(self):
        ds = MockDownstream(faults={"order:ORD-2001:fulfillment": [APIError(429, 61)]})
        self.flow = Workflow(self.secret, ds)
        self.send(self.events[0])
        self.assertEqual(self.flow.process("EVT-001"), "deferred")
        self.assertEqual(self.flow.retry_delays, [])
        self.assertEqual(ds.effects, {})

    def test_response_lost_after_commit_replay_safe(self):
        ds = MockDownstream(after_commit_faults={"order:ORD-2001:fulfillment": [APIError(503)]})
        self.flow = Workflow(self.secret, ds)
        self.send(self.events[0])
        self.assertEqual(self.flow.process("EVT-001"), "completed")
        self.assertEqual(ds.calls.count("order:ORD-2001:fulfillment"), 2)
        self.assertEqual(len(ds.effects), 3)

    def test_checkpoint_resume_after_retry_exhaustion(self):
        ds = MockDownstream(faults={"order:ORD-2001:status": [APIError(503)] * 3})
        self.flow = Workflow(self.secret, ds)
        self.send(self.events[0])
        self.assertEqual(self.flow.process("EVT-001"), "deferred")
        self.assertEqual(list(ds.effects), ["order:ORD-2001:fulfillment"])
        self.assertEqual(self.flow.process("EVT-001"), "completed")
        self.assertEqual(ds.calls.count("order:ORD-2001:fulfillment"), 1)
        self.assertEqual(len(ds.effects), 3)

    def test_permanent_failure_stops_dependent_actions(self):
        ds = MockDownstream(faults={"order:ORD-2001:fulfillment": [APIError(422)]})
        self.flow = Workflow(self.secret, ds)
        self.send(self.events[0])
        self.assertEqual(self.flow.process("EVT-001"), "failed")
        self.assertEqual(ds.calls, ["order:ORD-2001:fulfillment"])
        self.assertEqual(ds.effects, {})

    def test_bool_is_not_integer_quantity(self):
        evt = copy.deepcopy(self.events[0])
        evt["order"]["items"][0]["quantity"] = True
        self.send(evt)
        self.flow.process("EVT-001")
        self.assertEqual(self.flow.events["EVT-001"]["route"], "manual_review")

    def test_summary_omits_secrets_signatures_and_raw_event(self):
        self.send(self.events[0])
        self.flow.process("EVT-001")
        text = str(self.flow.summary())
        self.assertNotIn(self.secret.decode(), text)
        self.assertNotIn("sha256=", text)
        self.assertNotIn("'digest'", text)
        self.assertNotIn("'event':", text)


if __name__ == "__main__":
    unittest.main()
