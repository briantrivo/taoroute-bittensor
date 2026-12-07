"""Probe live Bittensor Finney Mainnet & Testnet RPC and print a Finney-anchored routing receipt."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.finney_client import probe_subtensor_network
from src.subnet_router import SubnetRouterEngine

if __name__ == "__main__":
    finney = probe_subtensor_network("finney")
    testnet = probe_subtensor_network("testnet")
    router = SubnetRouterEngine()
    receipt = router.route_task(
        task_type="reasoning",
        prompt_text="Compare decentralized inference latency vs centralized API spend for 50M tokens/month",
        monthly_million_tokens=50.0,
        finney_anchor=finney,
    )
    print(json.dumps({"finney": finney, "testnet": testnet, "sample_receipt": receipt}, indent=2))
