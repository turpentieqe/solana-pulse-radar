import json
import os
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from coingecko_client import _read_env_key, get_solana_pulse_snapshot
from solana_rpc import inspect_wallet

STATIC_DIR = Path(__file__).parent / "static"


class PulseHandler(BaseHTTPRequestHandler):
    def _send_json(self, code: int, payload: dict) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path in ("/", "/index.html"):
            html = (STATIC_DIR / "index.html").read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)
            return

        if parsed.path == "/api/pulse":
            try:
                snap = get_solana_pulse_snapshot()
                self._send_json(HTTPStatus.OK, snap)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_GATEWAY, {"error": str(exc)})
            return

        if parsed.path == "/api/wallet":
            qs = parse_qs(parsed.query)
            addr = (qs.get("address") or [""])[0]
            try:
                snap = get_solana_pulse_snapshot()
                sol_price = float((snap.get("summary") or {}).get("sol_price_usd") or 0.0)
                info = inspect_wallet(addr, sol_price_usd=sol_price)
                self._send_json(HTTPStatus.OK, info)
            except ValueError as ve:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(ve)})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_GATEWAY, {"error": str(exc)})
            return

        self.send_error(HTTPStatus.NOT_FOUND, "Not Found")

    def log_message(self, format: str, *args) -> None:
        pass


def main() -> None:
    port = int(_read_env_key("PORT") or os.environ.get("PORT", "8765"))
    server = ThreadingHTTPServer(("127.0.0.1", port), PulseHandler)
    print(f"Solana Pulse Radar running at http://127.0.0.1:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
