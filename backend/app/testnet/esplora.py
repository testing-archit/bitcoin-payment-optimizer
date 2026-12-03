"""Minimal Esplora (mempool.space-compatible) HTTP client for test networks."""

import re

import httpx

TXID_PATTERN = re.compile(r"^[0-9a-f]{64}$")


class EsploraError(RuntimeError):
    """Raised when the block explorer is unreachable or rejects a request."""


class EsploraClient:
    def __init__(self, base_url: str, timeout_seconds: float = 12.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout_seconds

    def _request(self, method: str, path: str, **kwargs) -> httpx.Response:
        try:
            response = httpx.request(
                method, f"{self.base_url}{path}", timeout=self.timeout, **kwargs
            )
        except httpx.HTTPError as error:
            raise EsploraError(f"Block explorer unreachable ({self.base_url}): {error}") from error
        if response.status_code >= 400:
            raise EsploraError(f"Explorer rejected {path}: {response.text.strip()[:300]}")
        return response

    def tip_height(self) -> int:
        return int(self._request("GET", "/blocks/tip/height").text)

    def address_utxos(self, address: str) -> list[dict]:
        return self._request("GET", f"/address/{address}/utxo").json()

    def recommended_fees(self) -> dict[str, float]:
        return self._request("GET", "/v1/fees/recommended").json()

    def mempool(self) -> dict:
        return self._request("GET", "/mempool").json()

    def tx_status(self, txid: str) -> dict:
        if not TXID_PATTERN.match(txid):
            raise ValueError("txid must be 64 lowercase hex characters")
        return self._request("GET", f"/tx/{txid}/status").json()

    def broadcast(self, raw_tx_hex: str) -> str:
        return self._request("POST", "/tx", content=raw_tx_hex).text.strip()
