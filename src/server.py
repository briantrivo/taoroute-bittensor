"""HTTP server exposing TaoRoute Studio API & static web UI."""

from __future__ import annotations

import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.finney_client import probe_subtensor_network
from src.subnet_router import SUBNET_CATALOG, SubnetRouterEngine


def create_server(host: str = "127.0.0.1", port: int = 8830) -> ThreadingHTTPServer:
    router = SubnetRouterEngine()

    class Handler(BaseHTTPRequestHandler):
        def _send_json(self, code: int, payload: Any) -> None:
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, format: str, *args: Any) -> None:
            return

        def do_GET(self) -> None:
            if self.path == "/health":
                self._send_json(200, {"ok": True, "service": "taoroute-bittensor", "subnets": len(SUBNET_CATALOG)})
                return
            if self.path == "/api/subnets":
                self._send_json(200, {"subnets": [s.__dict__ for s in SUBNET_CATALOG]})
                return
            if self.path.startswith("/api/finney/live"):
                try:
                    data = probe_subtensor_network("finney", timeout=8.0)
                    self._send_json(200, data)
                except Exception as exc:
                    self._send_json(503, {"error": str(exc)})
                return
            if self.path in ("/", "/index.html"):
                html_path = ROOT / "web" / "index.html"
                body = html_path.read_bytes() if html_path.exists() else b"<h1>TaoRoute Studio</h1>"
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            self._send_json(404, {"error": "Not found"})

        def do_POST(self) -> None:
            if self.path == "/api/route":
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
                try:
                    req = json.loads(raw)
                    for n in req.get("degraded_netuids", []):
                        router.set_subnet_degraded(int(n), True)
                    res = router.route_task(
                        task_type=req.get("task_type", "chat"),
                        prompt_text=req.get("prompt_text", ""),
                        max_latency_ms=int(req.get("max_latency_ms", 800)),
                        w_cost=float(req.get("w_cost", 0.4)),
                        w_speed=float(req.get("w_speed", 0.3)),
                        w_quality=float(req.get("w_quality", 0.3)),
                        monthly_million_tokens=float(req.get("monthly_million_tokens", 25.0)),
                        finney_anchor=req.get("finney_anchor"),
                    )
                    router.degraded_netuids.clear()
                    self._send_json(200, res)
                except Exception as exc:
                    router.degraded_netuids.clear()
                    self._send_json(400, {"error": str(exc)})
                return
            self._send_json(404, {"error": "Not found"})

    return ThreadingHTTPServer((host, port), Handler)


if __name__ == "__main__":
    srv = create_server()
    print("TaoRoute Studio listening on http://127.0.0.1:8830")
    srv.serve_forever()
