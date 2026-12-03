"""Head-to-head comparison between a conventional wallet heuristic and the optimizer platform."""

from dataclasses import dataclass
from time import perf_counter

from app.algorithms.optimization.scorer import score_strategies
from app.algorithms.utxo.greedy import greedy_select
from app.core.constants import OPTIMIZATION_WEIGHTS
from app.core.schemas import PaymentRequest, PaymentStrategy, Scenario
from app.services.payment_optimizer import PaymentOptimizer
from app.services.strategy_generator import _onchain_strategy, generate_strategies

TRADITIONAL_STRATEGY_NAME = "Traditional wallet (on-chain, largest-first, fixed fee)"
DEFAULT_STATIC_FEE_RATE_SAT_VB = 10.0


@dataclass
class HeadToHead:
    traditional: PaymentStrategy
    platform: PaymentStrategy | None
    candidates_evaluated: int
    traditional_pool_rank: int | None
    platform_pool_score: float | None
    pool_size: int
    deltas: dict[str, float | None]
    traditional_runtime_ms: float
    platform_runtime_ms: float
    weights: dict[str, float]


def traditional_strategy(
    payment: PaymentRequest, scenario: Scenario, static_fee_rate_sat_vb: float
) -> PaymentStrategy:
    """Model a typical wallet: no Lightning, largest-first coin selection, hard-coded fee rate."""
    selection = greedy_select(
        scenario.wallet_utxos, payment.amount_sat or 0, static_fee_rate_sat_vb, "largest_first"
    )
    strategy = _onchain_strategy(
        name=TRADITIONAL_STRATEGY_NAME,
        selection=selection,
        payment=payment,
        scenario=scenario,
        fee_rate_sat_vb=static_fee_rate_sat_vb,
    )
    if strategy.feasible:
        strategy.explanation = (
            f"Baseline wallet behaviour: spends the largest UTXOs first at a fixed "
            f"{static_fee_rate_sat_vb:g} sat/vB regardless of mempool congestion, and never "
            "considers Lightning."
        )
    return strategy


def _percent_change(before: float, after: float) -> float | None:
    if before == 0:
        return None
    return round((before - after) / before * 100, 2)


def compute_deltas(traditional: PaymentStrategy, platform: PaymentStrategy | None) -> dict[str, float | None]:
    """Positive values always mean the platform improved on the traditional baseline."""
    if platform is None or not traditional.feasible:
        return {
            "fee_saved_sat": None,
            "fee_saved_pct": None,
            "latency_reduction_pct": None,
            "success_gain_pp": None,
            "privacy_risk_reduction_pp": None,
        }
    return {
        "fee_saved_sat": round(traditional.estimated_fee_sat - platform.estimated_fee_sat, 2),
        "fee_saved_pct": _percent_change(traditional.estimated_fee_sat, platform.estimated_fee_sat),
        "latency_reduction_pct": _percent_change(traditional.estimated_latency, platform.estimated_latency),
        "success_gain_pp": round((platform.success_probability - traditional.success_probability) * 100, 2),
        "privacy_risk_reduction_pp": round((traditional.privacy_risk - platform.privacy_risk) * 100, 2),
    }


def compare(
    payment: PaymentRequest,
    scenario: Scenario,
    static_fee_rate_sat_vb: float = DEFAULT_STATIC_FEE_RATE_SAT_VB,
) -> HeadToHead:
    """Run both approaches on the identical scenario and score them in one shared pool."""
    started = perf_counter()
    traditional = traditional_strategy(payment, scenario, static_fee_rate_sat_vb)
    traditional_ms = (perf_counter() - started) * 1_000

    started = perf_counter()
    result = PaymentOptimizer().recommend(payment, scenario)
    platform_ms = (perf_counter() - started) * 1_000

    # Re-score copies together so the baseline gets a rank on the same normalized scale.
    pool = [s.model_copy(deep=True) for s in generate_strategies(payment, scenario)]
    baseline_copy = traditional.model_copy(deep=True)
    ranked = score_strategies([*pool, baseline_copy], result.weights)
    traditional_rank = baseline_copy.rank if baseline_copy.feasible else None
    if traditional.feasible:
        traditional.final_score = baseline_copy.final_score
    # The platform's own final_score is normalized within its pool only; read its score from the
    # shared pool so it is directly comparable with the baseline's.
    recommended = result.recommended_strategy
    platform_copy = next((s for s in ranked if recommended and s.name == recommended.name), None)
    platform_pool_score = platform_copy.final_score if platform_copy else None

    return HeadToHead(
        traditional=traditional,
        platform=result.recommended_strategy,
        candidates_evaluated=len(result.all_strategies),
        traditional_pool_rank=traditional_rank,
        platform_pool_score=platform_pool_score,
        pool_size=len(ranked),
        deltas=compute_deltas(traditional, result.recommended_strategy),
        traditional_runtime_ms=round(traditional_ms, 3),
        platform_runtime_ms=round(platform_ms, 3),
        weights=result.weights or OPTIMIZATION_WEIGHTS["balanced"],
    )
