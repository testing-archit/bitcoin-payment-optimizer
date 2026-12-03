"""Request/response models for the optional live test-network mode."""

from datetime import datetime

from pydantic import BaseModel, Field

from app.core.schemas import (
    UTXO,
    FeeEstimate,
    MempoolState,
    Urgency,
    UTXOSelectionResult,
    UTXOSelectionWeights,
)


class NetworkInfo(BaseModel):
    key: str
    name: str
    explorer_url: str
    faucet_url: str
    block_interval_minutes: float


class TestnetStatus(BaseModel):
    label: str = "Live test-network data (coins have no monetary value)"
    configured: bool
    network: NetworkInfo
    setup_hint: str | None = None
    address: str | None = None
    address_explorer_url: str | None = None
    tip_height: int | None = None
    confirmed_balance_sat: int = 0
    unconfirmed_balance_sat: int = 0
    utxos: list[UTXO] = Field(default_factory=list)
    mempool_state: MempoolState | None = None


class TestnetPlanRequest(BaseModel):
    recipient: str = Field(min_length=14, max_length=100)
    amount_sat: int = Field(gt=0)
    urgency: Urgency = Urgency.NORMAL
    target_confirmation_blocks: int = Field(default=3, ge=1, le=144)
    fee_rate_override_sat_vb: float | None = Field(default=None, gt=0)
    weights: UTXOSelectionWeights = Field(default_factory=UTXOSelectionWeights)


class TestnetPlan(BaseModel):
    label: str = "Our algorithms on live test-network coins and live mempool data"
    network: NetworkInfo
    recipient: str
    amount_sat: int
    fee_rate_sat_vb: float
    fee_rate_source: str
    fee_estimate: FeeEstimate
    expected_latency_minutes_on_network: float
    mempool_state: MempoolState
    wallet_utxos: list[UTXO]
    results: list[UTXOSelectionResult]
    recommended_algorithm: str | None
    recommendation_reason: str


class TestnetSendRequest(BaseModel):
    recipient: str = Field(min_length=14, max_length=100)
    amount_sat: int = Field(gt=0)
    fee_rate_sat_vb: float = Field(gt=0)
    algorithm: str = Field(max_length=80)
    outpoints: list[str] = Field(min_length=1, max_length=50)
    confirm: bool = Field(description="Must be true: the user approved this exact transaction")


class TestnetSplitRequest(BaseModel):
    outputs: int = Field(default=8, ge=2, le=16)
    confirm: bool


class BroadcastResult(BaseModel):
    label: str = "Real signed transaction broadcast to a test network"
    txid: str
    explorer_url: str
    algorithm: str
    network: str
    inputs: list[str]
    amount_sat: int
    fee_sat: int
    change_sat: int
    model_vbytes: int
    actual_vsize: int
    requested_fee_rate_sat_vb: float
    actual_fee_rate_sat_vb: float
    broadcast_at: datetime


class TxStatus(BaseModel):
    txid: str
    confirmed: bool
    block_height: int | None = None
    confirmations: int = 0


class RecipientInfo(BaseModel):
    label: str
    address: str
    explorer_url: str
    confirmed_balance_sat: int = 0
    unconfirmed_balance_sat: int = 0
    created_at: datetime


class CreateRecipientRequest(BaseModel):
    label: str = Field(default="", max_length=40)


class ConfirmRequest(BaseModel):
    confirm: bool
