from pathlib import Path

import pytest
from embit import ec
from embit.networks import NETWORKS
from embit.transaction import Transaction

from app.config import Settings
from app.core.schemas import UTXOSelectionWeights
from app.testnet import schemas, wallet
from app.testnet.service import LiveTestnetProvider, mempool_state_from_explorer, split_values
from app.testnet.wallet import validate_testnet_address

# Imported via their modules so pytest does not try to collect the Test* classes.
PlanRequest, SendRequest = schemas.TestnetPlanRequest, schemas.TestnetSendRequest
SafetyError, Wallet = wallet.TestnetSafetyError, wallet.TestnetWallet

TEST_WIF = ec.PrivateKey(bytes([7] * 32)).wif(NETWORKS["signet"])
MAINNET_WIF = ec.PrivateKey(bytes([7] * 32)).wif(NETWORKS["main"])
RECIPIENT = Wallet(ec.PrivateKey(bytes([9] * 32)).wif(NETWORKS["signet"])).address


class FakeExplorer:
    def __init__(self, address: str) -> None:
        self.address = address
        self.broadcasts: list[str] = []
        self.other_utxos: dict[str, list[dict]] = {}
        self.utxos = [
            {"txid": f"{i:02x}" * 32, "vout": i % 3, "value": value,
             "status": {"confirmed": True, "block_height": 100 - i}}
            for i, value in enumerate([400_000, 150_000, 90_000, 61_000, 30_000])
        ] + [{"txid": "ee" * 32, "vout": 0, "value": 500_000, "status": {"confirmed": False}}]

    def tip_height(self) -> int:
        return 110

    def address_utxos(self, address: str) -> list[dict]:
        return self.utxos if address == self.address else self.other_utxos.get(address, [])

    def recommended_fees(self) -> dict:
        return {"fastestFee": 6, "halfHourFee": 3, "hourFee": 2, "economyFee": 1, "minimumFee": 1}

    def mempool(self) -> dict:
        return {"vsize": 250_000, "fee_histogram": [[5.0, 50_000], [2.0, 100_000], [0.0, 100_000]]}

    def broadcast(self, raw_hex: str) -> str:
        self.broadcasts.append(raw_hex)
        return Transaction.from_string(raw_hex).txid().hex()


@pytest.fixture
def provider(tmp_path: Path) -> LiveTestnetProvider:
    settings = Settings(testnet_wallet_wif=TEST_WIF, data_directory=tmp_path)
    live = LiveTestnetProvider(settings, client=None)
    live.client = FakeExplorer(live.wallet.address)
    return live


def test_mainnet_keys_and_addresses_are_refused() -> None:
    with pytest.raises(SafetyError):
        Wallet(MAINNET_WIF)
    for address in ["bc1qar0srrr7xfkvy5l643lydnw9re59gtzzwf5mdq", "1BoatSLRHtKNngkdXEeobR76b53LETtpyT"]:
        with pytest.raises(SafetyError):
            validate_testnet_address(address)
    assert validate_testnet_address(RECIPIENT)


def test_live_mempool_is_mapped_to_estimator_input_with_relay_floor() -> None:
    state = mempool_state_from_explorer(
        {"fastestFee": 6, "halfHourFee": 3, "hourFee": 2}, {"vsize": 5_000_000, "fee_histogram": [[0.0, 10]]}
    )
    assert state.congestion_level == "high"
    assert min(state.fee_rate_distribution) >= 1.0
    assert (state.low_priority_fee_rate, state.medium_priority_fee_rate, state.high_priority_fee_rate) == (2, 3, 6)


def test_plan_runs_all_selectors_on_spendable_real_coins(provider: LiveTestnetProvider) -> None:
    plan = provider.plan(PlanRequest(recipient=RECIPIENT, amount_sat=120_000))
    assert {r.algorithm for r in plan.results} >= {"greedy:largest_first", "branch_and_bound", "weighted_optimizer"}
    assert plan.recommended_algorithm
    unconfirmed = "ee" * 32
    for result in plan.results:
        assert all(u.txid != unconfirmed for u in result.selected_utxos)
    assert 1.0 <= plan.fee_rate_sat_vb <= plan.mempool_state.high_priority_fee_rate


def test_send_signs_the_approved_selection_and_matches_model_size(provider: LiveTestnetProvider) -> None:
    plan = provider.plan(PlanRequest(recipient=RECIPIENT, amount_sat=120_000, weights=UTXOSelectionWeights()))
    chosen = next(r for r in plan.results if r.algorithm == plan.recommended_algorithm)
    result = provider.send(SendRequest(
        recipient=RECIPIENT, amount_sat=120_000, fee_rate_sat_vb=plan.fee_rate_sat_vb,
        algorithm=chosen.algorithm, outpoints=[f"{u.txid}:{u.output_index}" for u in chosen.selected_utxos],
        confirm=True,
    ))
    tx = Transaction.from_string(provider.client.broadcasts[-1])
    assert tx.txid().hex() == result.txid
    assert sum(o.value for o in tx.vout) + result.fee_sat == sum(u.value_sat for u in chosen.selected_utxos)
    assert abs(result.actual_vsize - result.model_vbytes) <= 2
    assert result.actual_fee_rate_sat_vb >= plan.fee_rate_sat_vb * 0.98
    assert provider.status().address == provider.wallet.address


def test_send_refuses_unconfirmed_missing_or_unapproved_coins(provider: LiveTestnetProvider) -> None:
    base = dict(recipient=RECIPIENT, amount_sat=50_000, fee_rate_sat_vb=2, algorithm="x")
    with pytest.raises(SafetyError):
        provider.send(SendRequest(**base, outpoints=[f"{'ee' * 32}:0"], confirm=True))
    with pytest.raises(SafetyError):
        provider.send(SendRequest(**base, outpoints=[f"{'ab' * 32}:0"], confirm=True))
    with pytest.raises(SafetyError):
        provider.send(SendRequest(**base, outpoints=[f"{'00' * 32}:0"], confirm=False))
    assert provider.client.broadcasts == []


def test_split_creates_increasing_coins_above_dust() -> None:
    values = split_values(1_000_000, 6)
    assert sum(values) == 1_000_000 and values == sorted(values) and min(values) > 5_460


def test_generated_recipients_hide_keys_and_can_return_coins(provider: LiveTestnetProvider) -> None:
    created = provider.create_recipient("Demo merchant")
    assert created.address.startswith("tb1") and "wif" not in created.model_dump()
    assert [r.label for r in provider.list_recipients()] == ["Demo merchant"]
    assert oct(provider.recipients.path.stat().st_mode)[-3:] == "600"

    provider.client.other_utxos[created.address] = [
        {"txid": "aa" * 32, "vout": 1, "value": 40_000, "status": {"confirmed": True, "block_height": 105}}
    ]
    with pytest.raises(SafetyError):
        provider.delete_recipient(created.address)
    result = provider.sweep_recipient(created.address)
    tx = Transaction.from_string(provider.client.broadcasts[-1])
    assert len(tx.vout) == 1 and tx.vout[0].script_pubkey == provider.wallet.script_pubkey
    assert result.amount_sat + result.fee_sat == 40_000

    provider.client.other_utxos[created.address] = []
    provider.delete_recipient(created.address)
    assert provider.list_recipients() == []
