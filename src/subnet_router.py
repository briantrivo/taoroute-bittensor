"""Multi-Subnet Decentralized AI Task Router & Circuit-Breaker Failover Engine.

Built for 2026 Bittensor Global Hackathon — Track 3: Build with Bittensor Subnets.
Routes end-user AI workloads (reasoning, low-latency chat, quant signals, vision,
serverless GPU batch) across active Bittensor subnet services with deterministic
cost/latency/quality scoring, failover circuit-breaking, and Finney block-anchored receipts.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class SubnetService:
    netuid: int
    name: str
    category: str
    capabilities: tuple[str, ...]
    avg_latency_ms: int
    cost_per_1m_usd: float
    centralized_baseline_usd: float
    quality_score: float
    uptime_pct: float
    endpoint_hint: str


SUBNET_CATALOG: tuple[SubnetService, ...] = (
    SubnetService(
        netuid=1,
        name="SN1 Apex Text",
        category="reasoning",
        capabilities=("reasoning", "chat", "summarization"),
        avg_latency_ms=420,
        cost_per_1m_usd=0.65,
        centralized_baseline_usd=5.00,
        quality_score=94.5,
        uptime_pct=99.6,
        endpoint_hint="sn1.apex.bittensor.subnet",
    ),
    SubnetService(
        netuid=4,
        name="SN4 Targon Inference",
        category="chat",
        capabilities=("chat", "reasoning", "code"),
        avg_latency_ms=190,
        cost_per_1m_usd=0.28,
        centralized_baseline_usd=3.00,
        quality_score=91.8,
        uptime_pct=99.8,
        endpoint_hint="sn4.targon.bittensor.subnet",
    ),
    SubnetService(
        netuid=8,
        name="SN8 Taoshi PTN",
        category="quant",
        capabilities=("quant", "signals", "forecasting"),
        avg_latency_ms=310,
        cost_per_1m_usd=0.40,
        centralized_baseline_usd=6.50,
        quality_score=93.2,
        uptime_pct=99.5,
        endpoint_hint="sn8.taoshi.bittensor.subnet",
    ),
    SubnetService(
        netuid=19,
        name="SN19 Vision Inference",
        category="vision",
        capabilities=("vision", "image", "multimodal"),
        avg_latency_ms=540,
        cost_per_1m_usd=0.85,
        centralized_baseline_usd=8.00,
        quality_score=92.4,
        uptime_pct=99.2,
        endpoint_hint="sn19.vision.bittensor.subnet",
    ),
    SubnetService(
        netuid=64,
        name="SN64 Chutes Serverless",
        category="batch",
        capabilities=("batch", "chat", "code", "vision", "reasoning"),
        avg_latency_ms=260,
        cost_per_1m_usd=0.22,
        centralized_baseline_usd=3.50,
        quality_score=90.9,
        uptime_pct=99.7,
        endpoint_hint="sn64.chutes.bittensor.subnet",
    ),
)


def estimate_centralized_savings(subnet: SubnetService, monthly_million_tokens: float) -> dict[str, float]:
    """Compute monthly decentralized subnet spend vs centralized API baseline."""
    if monthly_million_tokens < 0:
        raise ValueError("monthly_million_tokens must be >= 0")
    subnet_cost = round(subnet.cost_per_1m_usd * monthly_million_tokens, 2)
    central_cost = round(subnet.centralized_baseline_usd * monthly_million_tokens, 2)
    saved_usd = round(max(0.0, central_cost - subnet_cost), 2)
    saved_pct = round((saved_usd / central_cost * 100.0), 2) if central_cost > 0 else 0.0
    return {
        "monthly_million_tokens": monthly_million_tokens,
        "subnet_cost_usd": subnet_cost,
        "centralized_cost_usd": central_cost,
        "monthly_savings_usd": saved_usd,
        "savings_pct": saved_pct,
    }


class SubnetRouterEngine:
    """Multi-objective Bittensor subnet router with circuit-breaker failover & receipt hashing."""

    def __init__(self, catalog: tuple[SubnetService, ...] = SUBNET_CATALOG) -> None:
        self.catalog = catalog
        self.degraded_netuids: set[int] = set()

    def set_subnet_degraded(self, netuid: int, degraded: bool = True) -> None:
        if degraded:
            self.degraded_netuids.add(int(netuid))
        else:
            self.degraded_netuids.discard(int(netuid))

    def score_subnet(
        self,
        subnet: SubnetService,
        w_cost: float = 0.4,
        w_speed: float = 0.3,
        w_quality: float = 0.3,
    ) -> float:
        cost_norm = max(0.0, min(100.0, (1.0 - (subnet.cost_per_1m_usd / 1.5)) * 100.0))
        speed_norm = max(0.0, min(100.0, (1.0 - (subnet.avg_latency_ms / 1000.0)) * 100.0))
        qual_norm = max(0.0, min(100.0, subnet.quality_score))
        total_w = max(1e-6, w_cost + w_speed + w_quality)
        score = (w_cost * cost_norm + w_speed * speed_norm + w_quality * qual_norm) / total_w
        return round(score, 2)

    def route_task(
        self,
        task_type: str,
        prompt_text: str,
        max_latency_ms: int = 800,
        w_cost: float = 0.4,
        w_speed: float = 0.3,
        w_quality: float = 0.3,
        monthly_million_tokens: float = 25.0,
        finney_anchor: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        clean_task = str(task_type or "").strip().lower()
        clean_prompt = str(prompt_text or "").strip()
        if not clean_prompt:
            raise ValueError("prompt_text must not be empty")
        if max_latency_ms <= 0:
            raise ValueError("max_latency_ms must be positive")

        candidates = [
            s for s in self.catalog
            if clean_task in s.capabilities or s.category == clean_task
        ]
        if not candidates:
            candidates = list(self.catalog)

        healthy = [
            s for s in candidates
            if s.netuid not in self.degraded_netuids and s.avg_latency_ms <= max_latency_ms
        ]
        failover_triggered = False
        if not healthy:
            healthy = [s for s in self.catalog if s.netuid not in self.degraded_netuids]
            failover_triggered = True
        if not healthy:
            raise RuntimeError("All Bittensor subnets are degraded — circuit breaker open")

        ranked = sorted(
            healthy,
            key=lambda s: (-self.score_subnet(s, w_cost, w_speed, w_quality), s.avg_latency_ms, s.netuid),
        )
        selected = ranked[0]
        fallback = ranked[1] if len(ranked) > 1 else None
        if any(s.netuid in self.degraded_netuids for s in candidates):
            failover_triggered = True

        savings = estimate_centralized_savings(selected, monthly_million_tokens)
        anchor_block = int((finney_anchor or {}).get("block_height", 0))
        anchor_hash = str((finney_anchor or {}).get("parent_hash", "offline-sim"))

        receipt_payload = {
            "task_type": clean_task,
            "prompt_sha256": hashlib.sha256(clean_prompt.encode("utf-8")).hexdigest()[:16],
            "selected_netuid": selected.netuid,
            "selected_name": selected.name,
            "score": self.score_subnet(selected, w_cost, w_speed, w_quality),
            "failover_triggered": failover_triggered,
            "finney_block_height": anchor_block,
            "finney_parent_hash": anchor_hash,
        }
        receipt_digest = hashlib.sha256(
            json.dumps(receipt_payload, sort_keys=True).encode("utf-8")
        ).hexdigest()

        return {
            "selected": {
                "netuid": selected.netuid,
                "name": selected.name,
                "category": selected.category,
                "avg_latency_ms": selected.avg_latency_ms,
                "cost_per_1m_usd": selected.cost_per_1m_usd,
                "quality_score": selected.quality_score,
                "uptime_pct": selected.uptime_pct,
                "endpoint_hint": selected.endpoint_hint,
                "route_score": self.score_subnet(selected, w_cost, w_speed, w_quality),
            },
            "backup": (
                {"netuid": fallback.netuid, "name": fallback.name, "avg_latency_ms": fallback.avg_latency_ms}
                if fallback
                else None
            ),
            "failover_triggered": failover_triggered,
            "degraded_netuids": sorted(self.degraded_netuids),
            "savings": savings,
            "finney_anchor": {
                "block_height": anchor_block,
                "parent_hash": anchor_hash,
            },
            "receipt_sha256": receipt_digest,
        }
