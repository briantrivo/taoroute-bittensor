# TaoRoute Studio — Multi-Subnet Decentralized AI Router & Cost-SLA Arbitrageur

Built for **2026 Bittensor Global Hackathon** (**Track 3: Build with Bittensor Subnets**, complementary to our Track 2 tool `TaoLens Audit`).

- **Live Web App (GitHub Pages):** https://briantrivo.github.io/taoroute-bittensor/
- **Public 1080p Demo Video (YouTube):** https://youtu.be/pcCc1vJtfCg
- **GitHub Repository:** https://github.com/briantrivo/taoroute-bittensor
- **License:** MIT

## Capabilities (Application Powered by Bittensor Subnets)
1. **Multi-Objective AI Workload Routing (`src/subnet_router.py`):** Dynamically routes end-user tasks (`reasoning`, `chat`, `quant`, `vision`, `batch`) across **5 Bittensor subnets** (`SN1 Apex`, `SN4 Targon`, `SN8 Taoshi PTN`, `SN19 Vision`, `SN64 Chutes Serverless`) based on Cost, Latency SLA, and Quality weights.
2. **Automatic Circuit-Breaker Failover:** When a target subnet degrades (e.g., `SN19 Vision` fails during a multimodal inference request), `SubnetRouterEngine` automatically reroutes onto healthy generalist `SN64 Chutes` while sealing `failover_triggered: true` inside the deterministic `SHA-256` receipt.
3. **Centralized vs Decentralized Cost Calculator:** Quantifies monthly savings for startups switching 5M–250M monthly tokens onto Bittensor subnets (up to >90% cost reduction vs centralized API baselines).
4. **Live Finney & Testnet JSON-RPC Anchor (`src/finney_client.py`, `scripts/probe_finney.py`):** Directly queries `https://entrypoint-finney.opentensor.ai:443` (**live verified Finney block `#9,671,490`**, `128` peers, `spec_version=498`) and `https://test.finney.opentensor.ai:443` (**live Testnet block `#8,609,984`**) with zero external packages to anchor routing receipts to real Subtensor blocks.

## Verification
```bash
python -m unittest discover -s tests -v   # 15/15 unit & HTTP API integration tests PASS
python scripts/probe_finney.py            # Query live Finney Mainnet & Testnet blocks
python src/server.py                      # Start local router UI & API on :8830
```
