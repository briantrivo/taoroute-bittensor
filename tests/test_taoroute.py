"""15 deterministic unit & HTTP server integration tests for TaoRoute Studio (Bittensor Track 3)."""

from __future__ import annotations

import json
import sys
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.server import create_server
from src.subnet_router import (
    SUBNET_CATALOG,
    SubnetRouterEngine,
    estimate_centralized_savings,
)


class TestTaoRouteStudio(unittest.TestCase):
    def test_01_catalog_covers_5_bittensor_subnet_categories(self) -> None:
        netuids = [s.netuid for s in SUBNET_CATALOG]
        self.assertEqual(netuids, [1, 4, 8, 19, 64])
        cats = {s.category for s in SUBNET_CATALOG}
        self.assertEqual(cats, {"reasoning", "chat", "quant", "vision", "batch"})

    def test_02_estimate_centralized_savings_exact_math(self) -> None:
        sn64 = next(s for s in SUBNET_CATALOG if s.netuid == 64)
        res = estimate_centralized_savings(sn64, 40.0)
        self.assertEqual(res["subnet_cost_usd"], 8.80)
        self.assertEqual(res["centralized_cost_usd"], 140.00)
        self.assertEqual(res["monthly_savings_usd"], 131.20)
        self.assertGreater(res["savings_pct"], 90.0)

    def test_03_estimate_savings_rejects_negative_tokens(self) -> None:
        with self.assertRaises(ValueError):
            estimate_centralized_savings(SUBNET_CATALOG[0], -5.0)

    def test_04_cost_first_routing_picks_cheapest_capable_subnet(self) -> None:
        r = SubnetRouterEngine()
        out = r.route_task("chat", "Stream low-latency copilot tokens", w_cost=0.9, w_speed=0.05, w_quality=0.05)
        self.assertEqual(out["selected"]["netuid"], 64)
        self.assertFalse(out["failover_triggered"])

    def test_05_quality_first_reasoning_prefers_sn1_apex(self) -> None:
        r = SubnetRouterEngine()
        out = r.route_task("reasoning", "Deep synthesis memo", max_latency_ms=600, w_cost=0.0, w_speed=0.0, w_quality=1.0)
        self.assertEqual(out["selected"]["netuid"], 1)

    def test_06_speed_first_chat_prefers_sn4_targon(self) -> None:
        r = SubnetRouterEngine()
        out = r.route_task("chat", "Fast voice agent turnaround", max_latency_ms=300, w_cost=0.1, w_speed=0.8, w_quality=0.1)
        self.assertEqual(out["selected"]["netuid"], 4)

    def test_07_quant_routing_selects_sn8_taoshi(self) -> None:
        r = SubnetRouterEngine()
        out = r.route_task("quant", "Generate BTC/TAO alpha signal vector", max_latency_ms=500)
        self.assertEqual(out["selected"]["netuid"], 8)

    def test_08_vision_routing_picks_sn19_when_quality_weighted(self) -> None:
        r = SubnetRouterEngine()
        out = r.route_task("vision", "Inspect medical scan frame", max_latency_ms=700, w_cost=0.0, w_speed=0.0, w_quality=1.0)
        self.assertEqual(out["selected"]["netuid"], 19)

    def test_09_circuit_breaker_failover_when_primary_degraded(self) -> None:
        r = SubnetRouterEngine()
        r.set_subnet_degraded(19, True)
        out = r.route_task("vision", "Analyze scene frames", max_latency_ms=700)
        self.assertTrue(out["failover_triggered"])
        self.assertNotEqual(out["selected"]["netuid"], 19)
        self.assertEqual(out["selected"]["netuid"], 64)

    def test_10_circuit_breaker_raises_if_all_subnets_degraded(self) -> None:
        r = SubnetRouterEngine()
        for s in SUBNET_CATALOG:
            r.set_subnet_degraded(s.netuid, True)
        with self.assertRaises(RuntimeError):
            r.route_task("chat", "Should fail safely when zero healthy subnets exist")

    def test_11_empty_prompt_and_bad_latency_raise_value_error(self) -> None:
        r = SubnetRouterEngine()
        with self.assertRaises(ValueError):
            r.route_task("chat", "   ")
        with self.assertRaises(ValueError):
            r.route_task("chat", "Valid prompt", max_latency_ms=0)

    def test_12_finney_block_anchor_changes_receipt_sha256_deterministically(self) -> None:
        r = SubnetRouterEngine()
        a1 = r.route_task("chat", "Same prompt", finney_anchor={"block_height": 9660500, "parent_hash": "0xabc"})
        a2 = r.route_task("chat", "Same prompt", finney_anchor={"block_height": 9660500, "parent_hash": "0xabc"})
        b1 = r.route_task("chat", "Same prompt", finney_anchor={"block_height": 9660501, "parent_hash": "0xdef"})
        self.assertEqual(a1["receipt_sha256"], a2["receipt_sha256"])
        self.assertNotEqual(a1["receipt_sha256"], b1["receipt_sha256"])
        self.assertEqual(a1["finney_anchor"]["block_height"], 9660500)

    def test_13_unknown_task_gracefully_routes_across_catalog(self) -> None:
        r = SubnetRouterEngine()
        out = r.route_task("custom-modality", "Run multi-subnet fallback")
        self.assertIn(out["selected"]["netuid"], [1, 4, 8, 19, 64])

    def test_14_http_server_health_subnets_and_route_e2e(self) -> None:
        srv = create_server("127.0.0.1", 0)
        port = srv.server_address[1]
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=5) as r:
                health = json.loads(r.read().decode("utf-8"))
            self.assertTrue(health["ok"])
            self.assertEqual(health["subnets"], 5)

            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/route",
                data=json.dumps({
                    "task_type": "vision",
                    "prompt_text": "Segment CT frame",
                    "degraded_netuids": [19],
                    "monthly_million_tokens": 30,
                }).encode("utf-8"),
                method="POST",
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                routed = json.loads(resp.read().decode("utf-8"))
            self.assertTrue(routed["failover_triggered"])
            self.assertEqual(routed["selected"]["netuid"], 64)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_15_http_server_rejects_empty_prompt_with_400(self) -> None:
        srv = create_server("127.0.0.1", 0)
        port = srv.server_address[1]
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/route",
                data=json.dumps({"task_type": "chat", "prompt_text": ""}).encode("utf-8"),
                method="POST",
                headers={"Content-Type": "application/json"},
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req, timeout=5)
            self.assertEqual(ctx.exception.code, 400)
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
