"""Live test-network mode: real coins and mempool in, the project's algorithms in the middle.

The selection algorithms are exactly the ones used in simulation. Only the data source
(a public Esplora explorer) and the final signing/broadcast step are new.
"""

import json
import logging
import threading
from datetime import UTC, datetime
from math import ceil

from app.algorithms.fees.estimator import estimate_dynamic_fee
from app.algorithms.fees.size_model import estimate_vbytes, evaluate_selection
from app.algorithms.utxo.branch_and_bound import branch_and_bound_select
from app.algorithms.utxo.greedy import greedy_select
from app.algorithms.utxo.weighted_optimizer import weighted_select
from app.config import Settings
from app.core.constants import DUST_THRESHOLD_SAT
from app.core.schemas import UTXO, CongestionLevel, MempoolState, UTXOSelectionResult
from app.providers.interfaces import BitcoinDataProvider
from app.testnet.esplora import EsploraClient
from app.testnet.networks import TestNetwork, resolve_network
from app.testnet.recipients import RecipientBook, StoredRecipient
from app.testnet.schemas import (
    BroadcastResult,
    NetworkInfo,
    RecipientInfo,
    TestnetPlan,
    TestnetPlanRequest,
    TestnetSendRequest,
    TestnetStatus,
    TxStatus,
)
from app.testnet.wallet import TestnetSafetyError, TestnetWallet, validate_testnet_address

logger = logging.getLogger(__name__)
MIN_RELAY_FEE_RATE = 1.0
# Every coin sits on one reused address, which caps privacy; the value is a labelled heuristic.
SINGLE_ADDRESS_PRIVACY_SCORE = 0.35
_send_lock = threading.Lock()


class TestnetNotConfigured(RuntimeError):
    """Raised when live mode is used before a test-network key is configured."""


def mempool_state_from_explorer(fees: dict, mempool: dict) -> MempoolState:
    """Convert live explorer fee data into the estimator's MempoolState input."""
    low = max(MIN_RELAY_FEE_RATE, float(fees.get("hourFee") or fees.get("economyFee") or 1))
    medium = max(low, float(fees.get("halfHourFee") or low))
    high = max(medium, float(fees.get("fastestFee") or medium))
    histogram = mempool.get("fee_histogram") or []
    total_vsize = sum(vsize for _, vsize in histogram) or 1
    distribution: list[float] = []
    for rate, vsize in histogram:
        distribution += [max(MIN_RELAY_FEE_RATE, float(rate))] * max(1, round(100 * vsize / total_vsize))
    distribution += [low, medium, high]
    backlog = int(mempool.get("vsize") or 0)
    congestion = (
        CongestionLevel.LOW
        if backlog < 1_000_000
        else CongestionLevel.MEDIUM
        if backlog < 4_000_000
        else CongestionLevel.HIGH
    )
    return MempoolState(
        backlog_vbytes=backlog,
        congestion_level=congestion,
        low_priority_fee_rate=low,
        medium_priority_fee_rate=medium,
        high_priority_fee_rate=high,
        fee_rate_distribution=sorted(distribution),
    )


def utxos_from_explorer(raw_utxos: list[dict], tip_height: int) -> list[UTXO]:
    """Map Esplora UTXO records to the project's UTXO model. Unconfirmed coins are unspendable."""
    utxos = []
    for item in raw_utxos:
        status = item.get("status") or {}
        confirmed = bool(status.get("confirmed"))
        confirmations = tip_height - int(status["block_height"]) + 1 if confirmed else 0
        utxos.append(
            UTXO(
                txid=item["txid"],
                output_index=int(item["vout"]),
                value_sat=int(item["value"]),
                confirmations=max(0, confirmations),
                script_type="p2wpkh",
                # Outputs of the same funding transaction are already linked on-chain.
                cluster_id=f"tx:{item['txid'][:10]}",
                age_blocks=max(0, confirmations),
                privacy_score=SINGLE_ADDRESS_PRIVACY_SCORE,
                spendable=confirmed,
            )
        )
    return sorted(utxos, key=lambda u: u.value_sat, reverse=True)


def outpoint(utxo: UTXO) -> str:
    return f"{utxo.txid}:{utxo.output_index}"


class LiveTestnetProvider(BitcoinDataProvider):
    """BitcoinDataProvider backed by a public test-network explorer."""

    def __init__(self, settings: Settings, client: EsploraClient | None = None) -> None:
        self.settings = settings
        self.network: TestNetwork = resolve_network(
            settings.testnet_network, settings.testnet_esplora_url
        )
        self.client = client or EsploraClient(self.network.esplora_url)
        self.wallet = (
            TestnetWallet(settings.testnet_wallet_wif) if settings.testnet_wallet_wif else None
        )
        self.recipients = RecipientBook(
            settings.data_directory / "generated" / "testnet_recipients.json", self.network.key
        )

    # BitcoinDataProvider -------------------------------------------------
    def get_mempool_state(self) -> MempoolState:
        return mempool_state_from_explorer(self.client.recommended_fees(), self.client.mempool())

    def get_fee_estimates(self) -> dict[str, float]:
        state = self.get_mempool_state()
        return {
            "low": state.low_priority_fee_rate,
            "medium": state.medium_priority_fee_rate,
            "high": state.high_priority_fee_rate,
        }

    def get_wallet_utxos(self) -> list[UTXO]:
        wallet = self._require_wallet()
        return utxos_from_explorer(self.client.address_utxos(wallet.address), self.client.tip_height())

    # Live mode -----------------------------------------------------------
    def network_info(self) -> NetworkInfo:
        n = self.network
        return NetworkInfo(
            key=n.key,
            name=n.name,
            explorer_url=n.explorer_url,
            faucet_url=n.faucet_url,
            block_interval_minutes=n.block_interval_minutes,
        )

    def status(self) -> TestnetStatus:
        if self.wallet is None:
            return TestnetStatus(
                configured=False,
                network=self.network_info(),
                setup_hint=(
                    "Run `python -m app.testnet.keygen` inside backend/ to create a test-network "
                    "key in backend/.env, then restart the API."
                ),
            )
        tip = self.client.tip_height()
        utxos = utxos_from_explorer(self.client.address_utxos(self.wallet.address), tip)
        return TestnetStatus(
            configured=True,
            network=self.network_info(),
            address=self.wallet.address,
            address_explorer_url=f"{self.network.explorer_url}/address/{self.wallet.address}",
            tip_height=tip,
            confirmed_balance_sat=sum(u.value_sat for u in utxos if u.spendable),
            unconfirmed_balance_sat=sum(u.value_sat for u in utxos if not u.spendable),
            utxos=utxos,
            mempool_state=self.get_mempool_state(),
        )

    def plan(self, request: TestnetPlanRequest) -> TestnetPlan:
        self._check_amount(request.amount_sat)
        validate_testnet_address(request.recipient)
        utxos = self.get_wallet_utxos()
        mempool_state = self.get_mempool_state()
        spendable = [u for u in utxos if u.spendable]
        # Size the fee estimate on a typical 2-input, 2-output payment from this wallet.
        typical_vbytes = estimate_vbytes(spendable[:2] or utxos[:2], output_count=2) if utxos else 141
        fee_estimate = estimate_dynamic_fee(
            mempool_state, typical_vbytes, request.urgency, request.target_confirmation_blocks
        )
        if request.fee_rate_override_sat_vb:
            fee_rate = request.fee_rate_override_sat_vb
            source = "Manual override"
        else:
            fee_rate = fee_estimate.recommended_fee_rate_sat_vb
            source = "PayGraph dynamic estimator on live mempool data"
            # On a near-empty test mempool one outlier can dominate the percentile model;
            # bidding above the explorer's projected next-block rate never confirms faster.
            if fee_rate > mempool_state.high_priority_fee_rate:
                fee_rate = mempool_state.high_priority_fee_rate
                source += " (capped at the next-block rate)"
        fee_rate = max(MIN_RELAY_FEE_RATE, round(fee_rate, 2))
        self._check_fee_rate(fee_rate)

        limits = {
            "max_search_nodes": self.settings.max_branch_and_bound_nodes,
            "timeout_seconds": self.settings.branch_and_bound_timeout_seconds,
        }
        shared = {"utxos": utxos, "payment_amount_sat": request.amount_sat, "fee_rate_sat_vb": fee_rate}
        results = [
            greedy_select(**shared, variant="largest_first"),
            branch_and_bound_select(**shared, **limits),
            weighted_select(**shared, weights=request.weights, **limits),
        ]
        recommended, reason = recommend(results)
        return TestnetPlan(
            network=self.network_info(),
            recipient=request.recipient.strip(),
            amount_sat=request.amount_sat,
            fee_rate_sat_vb=fee_rate,
            fee_rate_source=source,
            fee_estimate=fee_estimate,
            expected_latency_minutes_on_network=round(
                fee_estimate.estimated_confirmation_blocks * self.network.block_interval_minutes, 1
            ),
            mempool_state=mempool_state,
            wallet_utxos=utxos,
            results=results,
            recommended_algorithm=recommended,
            recommendation_reason=reason,
        )

    def send(self, request: TestnetSendRequest) -> BroadcastResult:
        if not request.confirm:
            raise TestnetSafetyError("Broadcast requires explicit confirmation (confirm=true)")
        self._check_amount(request.amount_sat)
        self._check_fee_rate(request.fee_rate_sat_vb)
        wallet = self._require_wallet()
        with _send_lock:
            available = {outpoint(u): u for u in self.get_wallet_utxos()}
            missing = [op for op in request.outpoints if op not in available]
            if missing:
                raise TestnetSafetyError(
                    f"Coin(s) no longer in the wallet: {', '.join(missing)}. Re-plan the payment."
                )
            selected = [available[op] for op in dict.fromkeys(request.outpoints)]
            if any(not u.spendable for u in selected):
                raise TestnetSafetyError("Unconfirmed coins cannot be spent. Wait for a block.")
            feasible, model_vbytes, _, change = evaluate_selection(
                selected, request.amount_sat, request.fee_rate_sat_vb
            )
            if not feasible:
                raise TestnetSafetyError("Selected coins do not cover the amount plus fee")
            signed = wallet.build_signed(
                selected,
                request.recipient,
                request.amount_sat,
                change,
                minimum_fee_rate_sat_vb=max(MIN_RELAY_FEE_RATE, request.fee_rate_sat_vb * 0.98),
            )
            if signed.fee_sat > self.settings.testnet_max_fee_sat:
                raise TestnetSafetyError(
                    f"Fee {signed.fee_sat} sat exceeds TESTNET_MAX_FEE_SAT "
                    f"({self.settings.testnet_max_fee_sat})"
                )
            broadcast_txid = self.client.broadcast(signed.raw_hex)
            if broadcast_txid != signed.txid:
                logger.warning("Explorer returned txid %s, expected %s", broadcast_txid, signed.txid)
        result = BroadcastResult(
            txid=signed.txid,
            explorer_url=f"{self.network.explorer_url}/tx/{signed.txid}",
            algorithm=request.algorithm,
            network=self.network.key,
            inputs=[outpoint(u) for u in selected],
            amount_sat=request.amount_sat,
            fee_sat=signed.fee_sat,
            change_sat=signed.change_sat,
            model_vbytes=model_vbytes,
            actual_vsize=signed.vsize,
            requested_fee_rate_sat_vb=request.fee_rate_sat_vb,
            actual_fee_rate_sat_vb=signed.fee_rate_sat_vb,
            broadcast_at=datetime.now(UTC),
        )
        record_broadcast(self.settings, result)
        return result

    def split(self, outputs: int) -> BroadcastResult:
        """Fan all confirmed coins out into varied-size outputs so selectors have real choices."""
        wallet = self._require_wallet()
        with _send_lock:
            coins = [u for u in self.get_wallet_utxos() if u.spendable]
            if not coins:
                raise TestnetSafetyError("No confirmed coins yet. Use the faucet and wait a block.")
            fee_rate = max(MIN_RELAY_FEE_RATE, self.get_mempool_state().medium_priority_fee_rate)
            self._check_fee_rate(fee_rate)
            fee = ceil(estimate_vbytes(coins, output_count=outputs) * fee_rate)
            spendable_total = sum(u.value_sat for u in coins) - fee
            values = split_values(spendable_total, outputs)
            signed = wallet.build_fan_out(coins, values)
            self.client.broadcast(signed.raw_hex)
        result = BroadcastResult(
            txid=signed.txid,
            explorer_url=f"{self.network.explorer_url}/tx/{signed.txid}",
            algorithm=f"demo split into {len(values)} coins",
            network=self.network.key,
            inputs=[outpoint(u) for u in coins],
            amount_sat=sum(values),
            fee_sat=signed.fee_sat,
            change_sat=0,
            model_vbytes=estimate_vbytes(coins, output_count=len(values)),
            actual_vsize=signed.vsize,
            requested_fee_rate_sat_vb=fee_rate,
            actual_fee_rate_sat_vb=signed.fee_rate_sat_vb,
            broadcast_at=datetime.now(UTC),
        )
        record_broadcast(self.settings, result)
        return result

    # Demo recipients -------------------------------------------------------
    def list_recipients(self) -> list[RecipientInfo]:
        tip = self.client.tip_height()
        return [self._recipient_info(row, tip) for row in self.recipients.list()]

    def create_recipient(self, label: str) -> RecipientInfo:
        return self._recipient_info(self.recipients.create(label), tip=None)

    def delete_recipient(self, address: str) -> None:
        info = next((r for r in self.list_recipients() if r.address == address), None)
        if info is None:
            raise TestnetSafetyError("Unknown recipient")
        if info.confirmed_balance_sat or info.unconfirmed_balance_sat:
            raise TestnetSafetyError("Send this recipient's coins back before removing it")
        self.recipients.delete(address)

    def sweep_recipient(self, address: str) -> BroadcastResult:
        """Send every confirmed coin held by a demo recipient back to the main wallet."""
        main = self._require_wallet()
        recipient = self.recipients.wallet(address)
        with _send_lock:
            coins = [
                u
                for u in utxos_from_explorer(
                    self.client.address_utxos(recipient.address), self.client.tip_height()
                )
                if u.spendable
            ]
            if not coins:
                raise TestnetSafetyError("This recipient has no confirmed coins to send back yet")
            fee_rate = max(MIN_RELAY_FEE_RATE, self.get_mempool_state().medium_priority_fee_rate)
            self._check_fee_rate(fee_rate)
            model_vbytes = estimate_vbytes(coins, output_count=1)
            amount = sum(u.value_sat for u in coins) - ceil(model_vbytes * fee_rate)
            if amount < DUST_THRESHOLD_SAT:
                raise TestnetSafetyError("Balance is too small to cover the fee")
            signed = recipient.build_signed(coins, main.address, amount, 0, fee_rate)
            self.client.broadcast(signed.raw_hex)
        result = BroadcastResult(
            txid=signed.txid,
            explorer_url=f"{self.network.explorer_url}/tx/{signed.txid}",
            algorithm="return to main wallet",
            network=self.network.key,
            inputs=[outpoint(u) for u in coins],
            amount_sat=amount,
            fee_sat=signed.fee_sat,
            change_sat=0,
            model_vbytes=model_vbytes,
            actual_vsize=signed.vsize,
            requested_fee_rate_sat_vb=fee_rate,
            actual_fee_rate_sat_vb=signed.fee_rate_sat_vb,
            broadcast_at=datetime.now(UTC),
        )
        record_broadcast(self.settings, result)
        return result

    def _recipient_info(self, row: StoredRecipient, tip: int | None) -> RecipientInfo:
        utxos = (
            utxos_from_explorer(self.client.address_utxos(row.address), tip)
            if tip is not None
            else []
        )
        return RecipientInfo(
            label=row.label,
            address=row.address,
            explorer_url=f"{self.network.explorer_url}/address/{row.address}",
            confirmed_balance_sat=sum(u.value_sat for u in utxos if u.spendable),
            unconfirmed_balance_sat=sum(u.value_sat for u in utxos if not u.spendable),
            created_at=row.created_at,
        )

    def tx_status(self, txid: str) -> TxStatus:
        status = self.client.tx_status(txid)
        height = status.get("block_height")
        confirmations = self.client.tip_height() - height + 1 if status.get("confirmed") else 0
        return TxStatus(
            txid=txid,
            confirmed=bool(status.get("confirmed")),
            block_height=height,
            confirmations=max(0, confirmations),
        )

    # Guards ---------------------------------------------------------------
    def _require_wallet(self) -> TestnetWallet:
        if self.wallet is None:
            raise TestnetNotConfigured(
                "Testnet wallet not configured. Run `python -m app.testnet.keygen` in backend/."
            )
        return self.wallet

    def _check_amount(self, amount_sat: int) -> None:
        if amount_sat < DUST_THRESHOLD_SAT:
            raise TestnetSafetyError(f"Amount must be at least {DUST_THRESHOLD_SAT} sat (dust limit)")
        if amount_sat > self.settings.testnet_max_send_sat:
            raise TestnetSafetyError(
                f"Amount exceeds TESTNET_MAX_SEND_SAT ({self.settings.testnet_max_send_sat} sat)"
            )

    def _check_fee_rate(self, fee_rate: float) -> None:
        if fee_rate > self.settings.testnet_max_fee_rate_sat_vb:
            raise TestnetSafetyError(
                f"Fee rate {fee_rate} sat/vB exceeds TESTNET_MAX_FEE_RATE_SAT_VB "
                f"({self.settings.testnet_max_fee_rate_sat_vb})"
            )


def recommend(results: list[UTXOSelectionResult]) -> tuple[str | None, str]:
    """Pick the feasible selection with the lowest fee, then privacy risk, then inputs."""
    feasible = [r for r in results if r.feasible]
    if not feasible:
        return None, "No algorithm found a feasible selection. Fund the wallet or lower the amount."
    best = min(
        feasible,
        key=lambda r: (
            r.estimated_fee_sat,
            r.privacy_risk,
            len(r.selected_utxos),
            r.algorithm.startswith("greedy"),
        ),
    )
    return best.algorithm, (
        f"Lowest fee ({best.estimated_fee_sat} sat), then lowest privacy risk "
        f"({best.privacy_risk:.0%}), then fewest inputs among feasible selections."
    )


def split_values(total_sat: int, outputs: int) -> list[int]:
    """Split a balance into increasing, Fibonacci-weighted coin sizes (all above dust)."""
    weights = [1, 2]
    while len(weights) < outputs:
        weights.append(weights[-1] + weights[-2])
    weights = weights[:outputs]
    values = [total_sat * w // sum(weights) for w in weights]
    values[-1] += total_sat - sum(values)
    if min(values) < 10 * DUST_THRESHOLD_SAT:
        raise TestnetSafetyError("Balance too small to split into that many coins")
    return values


def record_broadcast(settings: Settings, result: BroadcastResult) -> None:
    """Append each broadcast to a local JSONL log used by the history view and the report."""
    path = settings.data_directory / "generated" / "testnet_transactions.jsonl"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as handle:
            handle.write(result.model_dump_json() + "\n")
    except OSError:
        logger.exception("Could not record testnet broadcast %s", result.txid)


def load_history(settings: Settings, limit: int = 50) -> list[BroadcastResult]:
    path = settings.data_directory / "generated" / "testnet_transactions.jsonl"
    if not path.exists():
        return []
    rows = []
    for line in path.read_text().splitlines()[-limit:]:
        try:
            rows.append(BroadcastResult.model_validate(json.loads(line)))
        except ValueError:
            continue
    return list(reversed(rows))
