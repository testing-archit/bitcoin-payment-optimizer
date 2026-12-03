"""Pydantic schemas used across API, algorithms, and persisted scenario payloads."""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.constants import SATOSHIS_PER_BTC


class Urgency(StrEnum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    URGENT = "urgent"


class PreferredMode(StrEnum):
    AUTO = "auto"
    ONCHAIN = "onchain"
    LIGHTNING = "lightning"


class OptimizationProfile(StrEnum):
    BALANCED = "balanced"
    FEE_OPTIMIZED = "fee_optimized"
    SPEED_OPTIMIZED = "speed_optimized"
    RELIABILITY_OPTIMIZED = "reliability_optimized"
    PRIVACY_OPTIMIZED = "privacy_optimized"
    CUSTOM = "custom"


class CongestionLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class PaymentRail(StrEnum):
    ONCHAIN = "onchain"
    LIGHTNING = "lightning"


class PaymentRequest(BaseModel):
    """A requested simulated Bitcoin payment, represented safely without credentials."""

    payment_id: str = Field(default_factory=lambda: str(uuid4()))
    amount_btc: float | None = Field(default=None, gt=0)
    amount_sat: int | None = Field(default=None, gt=0)
    urgency: Urgency = Urgency.NORMAL
    target_confirmation_blocks: int = Field(default=3, ge=1, le=144)
    preferred_mode: PreferredMode = PreferredMode.AUTO
    optimization_profile: OptimizationProfile = OptimizationProfile.BALANCED
    custom_weights: dict[str, float] | None = None
    recipient_script_type: Literal["p2wpkh", "p2tr", "p2pkh", "p2sh", "p2wsh"] = "p2wpkh"

    @model_validator(mode="after")
    def derive_and_validate_amount(self) -> "PaymentRequest":
        """Require one positive amount and keep the two representations consistent."""
        if self.amount_btc is None and self.amount_sat is None:
            raise ValueError("Either amount_btc or amount_sat is required")
        calculated_sat = round(self.amount_btc * SATOSHIS_PER_BTC) if self.amount_btc else None
        if self.amount_sat is None:
            self.amount_sat = calculated_sat
        elif calculated_sat is not None and self.amount_sat != calculated_sat:
            raise ValueError("amount_btc and amount_sat must represent the same value")
        if self.amount_btc is None:
            self.amount_btc = self.amount_sat / SATOSHIS_PER_BTC
        return self

    @field_validator("custom_weights")
    @classmethod
    def validate_custom_weights(cls, weights: dict[str, float] | None) -> dict[str, float] | None:
        """Ensure custom multi-objective weights cover all lower-is-better objectives."""
        if weights is None:
            return weights
        expected = {"cost", "failure", "latency", "privacy"}
        if set(weights) != expected:
            raise ValueError("custom_weights must contain cost, failure, latency, and privacy")
        if any(weight < 0 for weight in weights.values()):
            raise ValueError("custom_weights cannot contain negative values")
        if abs(sum(weights.values()) - 1.0) > 0.01:
            raise ValueError("custom_weights must sum approximately to 1")
        return weights


class UTXO(BaseModel):
    txid: str
    output_index: int = Field(ge=0)
    value_sat: int = Field(gt=0)
    confirmations: int = Field(ge=0)
    script_type: str = "p2wpkh"
    cluster_id: str
    age_blocks: int = Field(ge=0)
    privacy_score: float = Field(ge=0, le=1)
    spendable: bool = True


class UTXOSelectionWeights(BaseModel):
    """Weights for normalized weighted UTXO selection metrics."""

    fee: float = Field(default=0.35, ge=0)
    input_count: float = Field(default=0.25, ge=0)
    change: float = Field(default=0.20, ge=0)
    privacy_risk: float = Field(default=0.20, ge=0)

    @model_validator(mode="after")
    def validate_sum(self) -> "UTXOSelectionWeights":
        if abs(sum(self.model_dump().values()) - 1.0) > 0.01:
            raise ValueError("UTXO selection weights must sum approximately to 1")
        return self


class UTXOSelectionResult(BaseModel):
    algorithm: str
    selected_utxos: list[UTXO] = Field(default_factory=list)
    total_selected_value_sat: int = Field(default=0, ge=0)
    payment_amount_sat: int = Field(gt=0)
    estimated_vbytes: int = Field(default=0, ge=0)
    estimated_fee_sat: int = Field(default=0, ge=0)
    change_sat: int = Field(default=0, ge=0)
    privacy_risk: float = Field(default=1, ge=0, le=1)
    runtime_ms: float = Field(default=0, ge=0)
    nodes_explored: int = Field(default=0, ge=0)
    feasible: bool
    termination_reason: str | None = None
    fallback_used: bool = False
    objective_score: float | None = Field(default=None, ge=0)
    waste_sat: float | None = None
    candidate_source: str | None = None


class UTXOComparisonRequest(BaseModel):
    utxos: list[UTXO]
    payment_amount_sat: int = Field(gt=0)
    fee_rate_sat_vb: float = Field(gt=0)
    greedy_variant: str = "largest_first"
    weighted_weights: UTXOSelectionWeights = Field(default_factory=UTXOSelectionWeights)
    recipient_script_type: Literal["p2wpkh", "p2tr", "p2pkh", "p2sh", "p2wsh"] = "p2wpkh"
    long_term_fee_rate: float = Field(default=10.0, gt=0)
    max_search_nodes: int = Field(default=100_000, ge=1, le=1_000_000)
    timeout_seconds: float = Field(default=2.0, gt=0, le=30)
    maximum_utxo_set_size: int = Field(default=18, ge=1, le=30)


class UTXOComparisonResponse(BaseModel):
    label: str = "Measured algorithm outputs from simulated inputs"
    results: list[UTXOSelectionResult]


class MempoolState(BaseModel):
    backlog_vbytes: int = Field(ge=0)
    congestion_level: CongestionLevel
    low_priority_fee_rate: float = Field(gt=0)
    medium_priority_fee_rate: float = Field(gt=0)
    high_priority_fee_rate: float = Field(gt=0)
    fee_rate_distribution: list[float] = Field(default_factory=list)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    historical_congestion_trend: list[float] = Field(default_factory=list)


class FeeEstimate(BaseModel):
    recommended_fee_rate_sat_vb: float = Field(gt=0)
    estimated_fee_sat: int = Field(ge=0)
    estimated_confirmation_blocks: float = Field(gt=0)
    expected_latency_minutes: float = Field(gt=0)
    probability_meeting_target: float = Field(ge=0, le=1)
    confidence: float = Field(ge=0, le=1)
    reasoning: str
    model_label: str


class FeeEstimateRequest(BaseModel):
    mempool_state: MempoolState
    transaction_vbytes: int = Field(default=141, gt=0, le=100_000)
    urgency: Urgency = Urgency.NORMAL
    target_confirmation_blocks: int = Field(default=3, ge=1, le=144)
    include_static_baseline: bool = True
    static_fee_rate_sat_vb: float = Field(default=5.0, gt=0)


class FeeEstimateResponse(BaseModel):
    label: str = "Simulated input assumptions and measured model outputs"
    dynamic_estimate: FeeEstimate
    static_baseline: FeeEstimate | None = None


class LightningNode(BaseModel):
    node_id: str
    alias: str | None = None
    degree: int = Field(default=0, ge=0)
    centrality: float | None = Field(default=None, ge=0, le=1)
    reliability_score: float | None = Field(default=None, ge=0, le=1)


class LightningChannel(BaseModel):
    channel_id: str
    source: str
    target: str
    capacity_sat: int = Field(gt=0)
    available_liquidity_sat: int = Field(ge=0)
    base_fee_msat: int = Field(ge=0)
    fee_rate_ppm: int = Field(ge=0)
    latency_ms: float = Field(gt=0)
    historical_success_rate: float = Field(ge=0, le=1)
    age_days: int = Field(ge=0)
    enabled: bool = True


class LightningGraphData(BaseModel):
    """Portable graph representation; NetworkX remains inside the simulation/routing layer."""

    nodes: list[LightningNode]
    channels: list[LightningChannel]
    source_node_id: str
    target_node_id: str


class RoutingWeights(BaseModel):
    """Relative weights over already normalized per-edge routing components."""

    fee_component: float = Field(default=1.0, ge=0)
    lambda_risk: float = Field(default=1.0, ge=0)
    mu_latency: float = Field(default=0.5, ge=0)

    @model_validator(mode="after")
    def require_active_component(self) -> "RoutingWeights":
        if sum(self.model_dump().values()) <= 0:
            raise ValueError("At least one routing edge-cost component must be positive")
        return self


class RoutingFindRequest(BaseModel):
    lightning_graph: LightningGraphData
    payment_amount_sat: int = Field(gt=0)
    algorithm: str = "dijkstra"
    source_node_id: str | None = None
    target_node_id: str | None = None
    k: int = Field(default=5, ge=1, le=20)
    weights: RoutingWeights = Field(default_factory=RoutingWeights)


class RoutingCompareRequest(BaseModel):
    lightning_graph: LightningGraphData
    payment_amount_sat: int = Field(gt=0)
    source_node_id: str | None = None
    target_node_id: str | None = None
    k: int = Field(default=5, ge=1, le=20)
    weights: RoutingWeights = Field(default_factory=RoutingWeights)


class RoutePart(BaseModel):
    """One HTLC of a multi-part payment."""

    nodes: list[str]
    channel_ids: list[str]
    amount_sat: int = Field(gt=0)
    routing_fee_sat: float = Field(ge=0)
    success_probability: float = Field(ge=0, le=1)


class RouteCandidate(BaseModel):
    route_id: str = Field(default_factory=lambda: str(uuid4()))
    nodes: list[str] = Field(default_factory=list)
    channel_ids: list[str] = Field(default_factory=list)
    hop_count: int = Field(default=0, ge=0)
    routing_fee_sat: float = Field(default=0, ge=0)
    latency_ms: float = Field(default=0, ge=0)
    minimum_liquidity_sat: int = Field(default=0, ge=0)
    predicted_success_probability: float = Field(default=0, ge=0, le=1)
    failure_risk: float = Field(default=1, ge=0, le=1)
    total_route_score: float = Field(default=0, ge=0)
    feasible: bool = False
    rejection_reason: str | None = None
    algorithm: str = "unknown"
    runtime_ms: float = Field(default=0, ge=0)
    parts: list[RoutePart] = Field(default_factory=list)


class RoutingFindResponse(BaseModel):
    label: str = "Measured route-search outputs on a simulated liquidity graph"
    routes: list[RouteCandidate]


class RoutingCompareResponse(BaseModel):
    label: str = "Measured same-scenario routing algorithm comparison"
    routes: list[RouteCandidate]


class PaymentStrategy(BaseModel):
    strategy_id: str = Field(default_factory=lambda: str(uuid4()))
    name: str
    payment_rail: PaymentRail
    selected_utxos: list[UTXO] = Field(default_factory=list)
    route: RouteCandidate | None = None
    fee_rate_sat_vb: float | None = Field(default=None, ge=0)
    estimated_fee_sat: float = Field(default=0, ge=0)
    estimated_latency: float = Field(default=0, ge=0)
    success_probability: float = Field(default=0, ge=0, le=1)
    failure_risk: float = Field(default=1, ge=0, le=1)
    privacy_risk: float = Field(default=0, ge=0, le=1)
    normalized_cost: float | None = Field(default=None, ge=0, le=1)
    normalized_latency: float | None = Field(default=None, ge=0, le=1)
    normalized_failure_risk: float | None = Field(default=None, ge=0, le=1)
    normalized_privacy_risk: float | None = Field(default=None, ge=0, le=1)
    final_score: float | None = Field(default=None, ge=0)
    feasible: bool
    rejection_reasons: list[str] = Field(default_factory=list)
    explanation: str = ""
    pareto_optimal: bool = False
    rank: int | None = Field(default=None, ge=1)


class Scenario(BaseModel):
    scenario_id: str = Field(default_factory=lambda: str(uuid4()))
    name: str
    preset: str | None = None
    random_seed: int
    payment_request: PaymentRequest
    wallet_utxos: list[UTXO]
    mempool_state: MempoolState
    lightning_graph: LightningGraphData
    assumptions: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class ScenarioGenerationRequest(BaseModel):
    preset: str = "low_congestion_high_liquidity"
    random_seed: int = 42
    payment_amount_sat: int = Field(default=250_000, gt=0)
    number_of_utxos: int = Field(default=12, ge=0, le=500)
    wallet_balance_sat: int = Field(default=1_500_000, ge=0)
    congestion_level: CongestionLevel | None = None
    lightning_node_count: int = Field(default=20, ge=2, le=500)
    average_degree: int = Field(default=4, ge=1, le=20)
    liquidity_level: str | None = None
    channel_reliability: float = Field(default=0.9, ge=0.1, le=0.999)


class HealthResponse(BaseModel):
    status: str
    app_name: str
    database: str
    mode: str
    safety_notice: str


class ErrorDetail(BaseModel):
    detail: str


class StoredModelMetadata(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    model_id: str
    model_name: str
    artifact_path: str
    feature_names: list[str]
    metrics: dict[str, Any]
    random_seed: int
    created_at: datetime


class MLDatasetRequest(BaseModel):
    size: int = Field(default=1_000, ge=100, le=50_000)
    random_seed: int = 42
    save_csv: bool = True


class MLDatasetResponse(BaseModel):
    label: str = "Synthetic labeled training data, not historical Lightning outcomes"
    rows: int
    random_seed: int
    success_rate: float = Field(ge=0, le=1)
    feature_names: list[str]
    csv_path: str | None = None


class MLTrainingRequest(BaseModel):
    dataset_path: str | None = None
    synthetic_dataset_size: int = Field(default=1_000, ge=100, le=50_000)
    model_names: list[str] = Field(
        default_factory=lambda: ["logistic_regression", "random_forest", "boosted"]
    )
    random_seed: int = 42
    cross_validation_folds: int = Field(default=3, ge=2, le=10)

    @field_validator("model_names")
    @classmethod
    def validate_model_names(cls, names: list[str]) -> list[str]:
        allowed = {"logistic_regression", "random_forest", "boosted"}
        if not names or not set(names).issubset(allowed):
            raise ValueError("model_names may include logistic_regression, random_forest, boosted")
        return list(dict.fromkeys(names))


class MLModelReport(BaseModel):
    model_id: str
    model_name: str
    artifact_path: str
    feature_names: list[str]
    metrics: dict[str, Any]
    random_seed: int


class MLTrainingResponse(BaseModel):
    label: str = "Held-out metrics on synthetic data; not a claim about live Lightning performance"
    models: list[MLModelReport]
    selected_model_id: str | None = None
    selection_reason: str = "Selected using validation discrimination, calibration, and F1; test metrics remain held out."


class MLPredictionRequest(BaseModel):
    model_id: str
    features: dict[str, float]


class MLPredictionResponse(BaseModel):
    label: str = "ML prediction from a synthetic-data trained model"
    model_id: str
    predicted_success_probability: float = Field(ge=0, le=1)


class RecommendationRequest(BaseModel):
    scenario_id: str
    payment: PaymentRequest
    custom_weights: dict[str, float] | None = None
    ml_model_id: str | None = None

    @field_validator("custom_weights")
    @classmethod
    def validate_recommendation_weights(cls, weights: dict[str, float] | None) -> dict[str, float] | None:
        return PaymentRequest.validate_custom_weights(weights)


class RecommendationResponse(BaseModel):
    label: str = "Simulated assumptions, model predictions, and measured algorithm outputs"
    recommended_strategy: PaymentStrategy | None
    runner_up_strategies: list[PaymentStrategy]
    pareto_frontier: list[PaymentStrategy]
    rejected_strategies: list[PaymentStrategy]
    all_strategies: list[PaymentStrategy]
    explanation: str
    weights: dict[str, float]
    scenario_summary: dict[str, Any]


class ExperimentRequest(BaseModel):
    experiment_type: str = "routing"
    seeds: list[int] = Field(default_factory=lambda: [1, 2, 3], min_length=1, max_length=30)
    repetitions: int = Field(default=1, ge=1, le=10)
    scenario: ScenarioGenerationRequest = Field(default_factory=ScenarioGenerationRequest)
    payment_amount_range: tuple[int, int] | None = None
    congestion_levels: list[CongestionLevel] = Field(default_factory=list)
    graph_sizes: list[int] = Field(default_factory=list)
    liquidity_levels: list[str] = Field(default_factory=list)
    urgency_levels: list[Urgency] = Field(default_factory=list)
    optimization_profiles: list[OptimizationProfile] = Field(default_factory=list)
    routing_k: int = Field(default=5, ge=1, le=10)
    static_fee_rate_sat_vb: float = Field(default=5.0, gt=0)

    @field_validator("experiment_type")
    @classmethod
    def validate_experiment_type(cls, value: str) -> str:
        if value not in {"utxo", "routing", "fee", "strategy", "ablation"}:
            raise ValueError("experiment_type must be utxo, routing, fee, strategy, or ablation")
        return value

    @field_validator("payment_amount_range")
    @classmethod
    def validate_payment_range(cls, value: tuple[int, int] | None) -> tuple[int, int] | None:
        if value and (value[0] <= 0 or value[1] < value[0]):
            raise ValueError("payment_amount_range must be positive and ordered")
        return value

    @field_validator("graph_sizes")
    @classmethod
    def validate_graph_sizes(cls, values: list[int]) -> list[int]:
        if any(value < 2 or value > 500 for value in values):
            raise ValueError("graph_sizes must each be between 2 and 500")
        return values


class ExperimentSummary(BaseModel):
    experiment_id: str
    experiment_type: str
    status: str
    parameters: dict[str, Any]
    aggregate_metrics: dict[str, Any] | None
    created_at: datetime
    completed_at: datetime | None


class ExperimentDetail(ExperimentSummary):
    runs: list[dict[str, Any]]


class ExperimentRunResponse(BaseModel):
    label: str = "Aggregate statistics calculated from actual seeded simulation runs"
    experiment: ExperimentDetail


class ComparisonRequest(BaseModel):
    scenario_id: str
    payment: PaymentRequest | None = None
    static_fee_rate_sat_vb: float = Field(default=10.0, gt=0, le=1_000)


class ComparisonResponse(BaseModel):
    label: str = "Measured head-to-head outputs on one simulated scenario"
    scenario_summary: dict[str, Any]
    traditional: PaymentStrategy
    platform: PaymentStrategy | None
    candidates_evaluated: int
    traditional_pool_rank: int | None
    pool_size: int
    deltas: dict[str, float | None]
    traditional_runtime_ms: float
    platform_runtime_ms: float
    weights: dict[str, float]


class BenchmarkRequest(BaseModel):
    seeds: list[int] = Field(default_factory=lambda: [1, 2, 3], min_length=1, max_length=20)
    presets: list[str] = Field(default_factory=list)
    static_fee_rate_sat_vb: float = Field(default=10.0, gt=0, le=1_000)


class BenchmarkRow(BaseModel):
    preset: str
    random_seed: int
    congestion_level: str
    platform_rail: str | None
    traditional_fee_sat: float | None
    platform_fee_sat: float | None
    traditional_latency_ms: float | None
    platform_latency_ms: float | None
    traditional_success: float | None
    platform_success: float | None
    traditional_privacy_risk: float | None
    platform_privacy_risk: float | None
    platform_wins_score: bool


class BenchmarkResponse(BaseModel):
    label: str = "Measured outputs across freshly generated simulated scenarios"
    rows: list[BenchmarkRow]
    summary: dict[str, float]


class RecentWindowFeeRequest(BaseModel):
    """Lowest included fee rate of each recent block (oldest first), e.g. its 10th percentile."""

    recent_inclusion_rates: list[float] = Field(min_length=1)
    target_confirmation_blocks: int = Field(default=3, ge=1, le=144)
    quantile: float = Field(default=0.9, gt=0, lt=1)
    window_blocks: int = Field(default=72, ge=1, le=2016)


class RecentWindowFeeResponse(BaseModel):
    recommended_fee_rate_sat_vb: float
    mode: str = "economy (recent-window quantile)"
    reasoning: str


class ConsolidationAdviceRequest(BaseModel):
    utxos: list[UTXO]
    current_fee_rate: float = Field(gt=0)
    fee_rate_history: list[float] = Field(min_length=1)
    min_coins: int = Field(default=30, ge=1)
    keep: int = Field(default=10, ge=1)
