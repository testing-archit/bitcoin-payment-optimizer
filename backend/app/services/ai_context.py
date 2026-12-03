"""Compact, factual simulator context used to ground LLM answers in measured outputs."""

import json
from typing import Any

from app.core.schemas import PaymentStrategy, Scenario
from app.services.traditional_comparison import DEFAULT_STATIC_FEE_RATE_SAT_VB, compare

SYSTEM_PROMPT = """You are PayGraph AI, the built-in copilot of PayGraph, a B.Tech research simulator that compares \
Bitcoin payment strategies (on-chain UTXO selection with Greedy / Branch-and-Bound / Weighted optimizers, dynamic fee \
estimation, Lightning routing with BFS / Dijkstra / K-shortest / min-cost flow, ML route-reliability prediction, and \
Pareto + weighted multi-objective ranking) against a traditional wallet baseline (on-chain only, largest-first coin \
selection, fixed fee rate).

Rules:
- Ground every number in the SIMULATOR CONTEXT JSON when it is provided. Never invent metrics. If something is not in \
the context, say so and suggest which page of the app would measure it.
- All data is synthetic simulation output, not live network data and not financial advice. Mention this briefly when \
giving results, without being preachy.
- Be honest about trade-offs: if the platform is worse on an objective (e.g. slightly lower reliability), say so and \
explain why the weighted profile still preferred it.
- Explain concepts clearly for a student / examiner audience. Keep answers concise: short paragraphs or bullet points, \
use **bold** for key numbers. No tables unless asked.
- The app never handles keys, signs or broadcasts transactions."""

NARRATOR_PROMPT = """You are narrating a live presentation of the PayGraph research project to an academic audience. \
Write a spoken-style script of 70-110 words for the requested slide or result, grounded strictly in the SIMULATOR \
CONTEXT numbers. Confident, clear, no markdown, no bullet points, no headings. End with one sentence of honest caveat \
or transition when appropriate."""


def _strategy_summary(strategy: PaymentStrategy | None) -> dict[str, Any] | None:
    if strategy is None:
        return None
    summary: dict[str, Any] = {
        "name": strategy.name,
        "rail": strategy.payment_rail,
        "feasible": strategy.feasible,
        "fee_sat": round(strategy.estimated_fee_sat, 2),
        "latency_ms": round(strategy.estimated_latency, 1),
        "success_probability": strategy.success_probability,
        "privacy_risk": strategy.privacy_risk,
        "weighted_score": strategy.final_score,
        "pareto_optimal": strategy.pareto_optimal,
    }
    if strategy.fee_rate_sat_vb is not None:
        summary["fee_rate_sat_vb"] = strategy.fee_rate_sat_vb
    if strategy.selected_utxos:
        summary["inputs"] = len(strategy.selected_utxos)
    if strategy.route is not None and strategy.route.feasible:
        summary["route_hops"] = strategy.route.hop_count
        summary["route_algorithm"] = strategy.route.algorithm
    if not strategy.feasible:
        summary["rejection_reasons"] = strategy.rejection_reasons
    return summary


def build_scenario_context(scenario: Scenario, static_fee_rate_sat_vb: float = DEFAULT_STATIC_FEE_RATE_SAT_VB) -> dict[str, Any]:
    """Run the traditional-vs-platform comparison and condense it into prompt-sized JSON."""
    mempool = scenario.mempool_state
    result = compare(scenario.payment_request, scenario, static_fee_rate_sat_vb)
    return {
        "scenario": {
            "name": scenario.name,
            "preset": scenario.preset,
            "random_seed": scenario.random_seed,
            "payment_amount_sat": scenario.payment_request.amount_sat,
            "urgency": scenario.payment_request.urgency,
            "wallet_utxo_count": len(scenario.wallet_utxos),
            "wallet_balance_sat": sum(u.value_sat for u in scenario.wallet_utxos),
            "mempool_congestion": mempool.congestion_level,
            "fee_rates_sat_vb": {
                "low": mempool.low_priority_fee_rate,
                "medium": mempool.medium_priority_fee_rate,
                "high": mempool.high_priority_fee_rate,
            },
            "lightning_nodes": len(scenario.lightning_graph.nodes),
            "lightning_channels": len(scenario.lightning_graph.channels),
        },
        "comparison": {
            "traditional_fixed_fee_rate_sat_vb": static_fee_rate_sat_vb,
            "traditional": _strategy_summary(result.traditional),
            "platform_recommendation": _strategy_summary(result.platform),
            "platform_candidates_evaluated": result.candidates_evaluated,
            "traditional_rank_in_shared_pool": result.traditional_pool_rank,
            "pool_size": result.pool_size,
            "deltas_positive_means_platform_better": result.deltas,
            "profile_weights": result.weights,
        },
    }


def render_context(context: dict[str, Any] | None, extra: dict[str, Any] | None = None) -> str:
    payload = {**(context or {}), **({"client_view": extra} if extra else {})}
    if not payload:
        return "SIMULATOR CONTEXT: none loaded (answer conceptually)."
    return "SIMULATOR CONTEXT (synthetic, measured by the simulator):\n" + json.dumps(payload, default=str)[:12000]
