"""Zero-dependency Bittensor Subtensor JSON-RPC client (Finney Mainnet & Testnet)."""

from __future__ import annotations

import json
import ssl
import time
import urllib.request
from typing import Any

FINNEY_RPC_URL = "https://entrypoint-finney.opentensor.ai:443"
TESTNET_RPC_URL = "https://test.finney.opentensor.ai:443"


def _build_opener() -> urllib.request.OpenerDirector:
    try:
        import certifi

        ctx = ssl.create_default_context(cafile=certifi.where())
    except Exception:
        ctx = ssl.create_default_context()
    return urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        urllib.request.HTTPSHandler(context=ctx),
    )


def rpc_call(url: str, method: str, params: list[Any] | None = None, timeout: float = 10.0) -> Any:
    payload = json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or []}
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        method="POST",
        headers={"Content-Type": "application/json", "User-Agent": "TaoRoute-Studio/1.0"},
    )
    opener = _build_opener()
    with opener.open(req, timeout=timeout) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    if "error" in body and body["error"]:
        raise RuntimeError(f"RPC error ({method}): {body['error']}")
    return body.get("result")


def probe_subtensor_network(network: str = "finney", timeout: float = 10.0) -> dict[str, Any]:
    """Fetch live chain identity, peer health, and latest finalized/head block anchor."""
    url = FINNEY_RPC_URL if network.lower() == "finney" else TESTNET_RPC_URL
    t0 = time.perf_counter()
    chain = rpc_call(url, "system_chain", timeout=timeout)
    health = rpc_call(url, "system_health", timeout=timeout)
    header = rpc_call(url, "chain_getHeader", timeout=timeout)
    runtime = rpc_call(url, "state_getRuntimeVersion", timeout=timeout)
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    hex_num = (header or {}).get("number", "0x0")
    block_height = int(hex_num, 16) if isinstance(hex_num, str) else int(hex_num or 0)
    return {
        "network": network.lower(),
        "endpoint": url,
        "chain": chain,
        "peers": int((health or {}).get("peers", 0)),
        "is_syncing": bool((health or {}).get("isSyncing", False)),
        "block_height": block_height,
        "parent_hash": (header or {}).get("parentHash", ""),
        "state_root": (header or {}).get("stateRoot", ""),
        "spec_version": int((runtime or {}).get("specVersion", 0)),
        "rpc_latency_ms": elapsed_ms,
    }
