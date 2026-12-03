"""Fee-aware consolidation advice.

Three years of real fees (paper, RQ3) showed that a wallet that minimises today's fee piles up
small coins, each of which costs 68 vB to spend later. Whether sweeping them now pays depends on
future fees: in that (low-fee) period, consolidating cut the high-fee-scenario cost of the wallet
by 20% but raised the expected cost by 8%. So instead of consolidating automatically, PayGraph
reports both sides and lets the user decide:

* trigger: more than `min_coins` coins, and the current rate at or below the 20th percentile of
  the recent history and at or below half its median (the policy evaluated in the paper);
* the sweep: the smallest coins, keeping `keep` coins, into one output;
* the economics: cost now, versus spending the same coins later at the historical median and
  90th-percentile rates.
"""

from __future__ import annotations

from math import ceil

import numpy as np
from pydantic import BaseModel, Field

from app.algorithms.fees.size_model import _input_vbytes, estimate_vbytes
from app.core.constants import DUST_THRESHOLD_SAT
from app.core.schemas import UTXO


class ConsolidationAdvice(BaseModel):
    should_consolidate: bool
    reason: str
    coins_to_sweep: list[UTXO] = Field(default_factory=list)
    swept_value_sat: int = 0
    cost_now_sat: int = 0
    cost_later_median_sat: int = 0
    cost_later_p90_sat: int = 0
    current_fee_rate: float
    trigger_fee_rate: float | None = None


def advise_consolidation(
    utxos: list[UTXO],
    current_fee_rate: float,
    fee_rate_history: list[float],
    *,
    min_coins: int = 30,
    keep: int = 10,
    percentile: float = 20.0,
    recent_window: int | None = None,
) -> ConsolidationAdvice:
    """`fee_rate_history` is oldest first. The percentile is taken over its last `recent_window`
    entries (all if None) and the median over all of it, e.g. 30 days and 6 months."""
    spendable = sorted((u for u in utxos if u.spendable), key=lambda u: u.value_sat)
    history = np.asarray(fee_rate_history, dtype=float)
    if len(spendable) <= min_coins:
        return ConsolidationAdvice(should_consolidate=False, current_fee_rate=current_fee_rate,
                                   reason=f"Only {len(spendable)} spendable coins (threshold {min_coins}).")
    if len(history) < 10:
        return ConsolidationAdvice(should_consolidate=False, current_fee_rate=current_fee_rate,
                                   reason="Not enough fee history to judge whether fees are low.")
    recent = history[-recent_window:] if recent_window else history
    low = float(np.percentile(recent, percentile))
    trigger = min(low, 0.5 * float(np.median(history)))
    sweep = spendable[: len(spendable) - keep]
    value = sum(u.value_sat for u in sweep)
    cost_now = ceil(estimate_vbytes(sweep, output_count=1) * current_fee_rate)
    input_vb = sum(_input_vbytes(u.script_type) for u in sweep)
    later_median = ceil(input_vb * float(np.median(history)))
    later_p90 = ceil(input_vb * float(np.percentile(history, 90)))
    advice = dict(coins_to_sweep=sweep, swept_value_sat=value, cost_now_sat=cost_now,
                  cost_later_median_sat=later_median, cost_later_p90_sat=later_p90,
                  current_fee_rate=current_fee_rate, trigger_fee_rate=round(trigger, 3))
    if value - cost_now <= DUST_THRESHOLD_SAT:
        return ConsolidationAdvice(should_consolidate=False, reason="The small coins are worth less than the sweep fee.", **advice)
    if current_fee_rate > trigger:
        return ConsolidationAdvice(
            should_consolidate=False,
            reason=(f"Fees are not low enough: {current_fee_rate:g} sat/vB is above the trigger of "
                    f"{trigger:.2f} sat/vB (the lower of the {percentile:g}th percentile and half the median)."),
            **advice,
        )
    return ConsolidationAdvice(
        should_consolidate=True,
        reason=(f"Fees are unusually low. Sweeping {len(sweep)} coins costs {cost_now:,} sat now, against about "
                f"{later_median:,} sat at the median rate or {later_p90:,} sat at the 90th-percentile rate later. "
                "It insures against high fees; if fees stay low it costs slightly more on average."),
        **advice,
    )
