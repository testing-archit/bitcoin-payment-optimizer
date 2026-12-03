"""Composes seeded synthetic wallet, mempool, and Lightning graph states into a Scenario."""

from dataclasses import dataclass

import numpy as np

from app.core.schemas import (
    CongestionLevel,
    LightningGraphData,
    PaymentRequest,
    Scenario,
    ScenarioGenerationRequest,
)
from app.simulation.lightning_generator import LightningGenerationConfig, generate_lightning_graph
from app.simulation.mempool_generator import generate_mempool_state
from app.simulation.wallet_generator import WalletGenerationConfig, generate_wallet


@dataclass(frozen=True)
class Preset:
    congestion: CongestionLevel
    liquidity: str
    amount_multiplier: float = 1.0
    urgency: str = "normal"
    profile: str = "balanced"


PRESETS: dict[str, Preset] = {
    "low_congestion_high_liquidity": Preset(CongestionLevel.LOW, "high"),
    "low_congestion_low_liquidity": Preset(CongestionLevel.LOW, "low"),
    "high_congestion_high_liquidity": Preset(CongestionLevel.HIGH, "high"),
    "high_congestion_low_liquidity": Preset(CongestionLevel.HIGH, "low"),
    "small_payment": Preset(CongestionLevel.MEDIUM, "medium", amount_multiplier=0.2),
    "large_payment": Preset(CongestionLevel.MEDIUM, "medium", amount_multiplier=4.0),
    "urgent_payment": Preset(CongestionLevel.HIGH, "high", urgency="urgent"),
    "privacy_sensitive_payment": Preset(
        CongestionLevel.MEDIUM, "medium", profile="privacy_optimized"
    ),
}


def _graph_summary(graph: LightningGraphData) -> dict[str, int]:
    return {"node_count": len(graph.nodes), "directed_channel_count": len(graph.channels)}


def generate_scenario(request: ScenarioGenerationRequest) -> Scenario:
    """Generate a complete scenario reproducibly from one user-supplied random seed."""
    preset = PRESETS.get(request.preset)
    if preset is None:
        raise ValueError(f"Unknown scenario preset: {request.preset}")
    rng = np.random.default_rng(request.random_seed)
    amount_sat = max(1, round(request.payment_amount_sat * preset.amount_multiplier))
    congestion = request.congestion_level or preset.congestion
    liquidity = request.liquidity_level or preset.liquidity
    payment = PaymentRequest(
        payment_id=f"payment-{request.random_seed}",
        amount_sat=amount_sat,
        urgency=preset.urgency,
        optimization_profile=preset.profile,
    )
    wallet = generate_wallet(
        WalletGenerationConfig(
            number_of_utxos=request.number_of_utxos,
            total_balance_sat=request.wallet_balance_sat,
        ),
        rng,
    )
    mempool = generate_mempool_state(congestion, rng, request.random_seed)
    graph = generate_lightning_graph(
        LightningGenerationConfig(
            number_of_nodes=request.lightning_node_count,
            average_degree=request.average_degree,
            payment_amount_sat=amount_sat,
            liquidity_level=liquidity,
            reliability=request.channel_reliability,
        ),
        rng,
    )
    return Scenario(
        name=f"{request.preset.replace('_', ' ').title()} (seed {request.random_seed})",
        preset=request.preset,
        random_seed=request.random_seed,
        payment_request=payment,
        wallet_utxos=wallet,
        mempool_state=mempool,
        lightning_graph=graph,
        assumptions={
            "label": "Simulated input assumptions",
            "wallet_balance_sat": request.wallet_balance_sat,
            "liquidity_level": liquidity,
            "topology_type": "small_world with connectivity guarantees",
            "graph": _graph_summary(graph),
        },
    )
