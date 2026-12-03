"""E8 - Size-model validation on a public test network (Mutinynet signet, coins have no value).

Broadcasts ~36 real signed transactions of varied shape through the app's own guarded testnet
service and compares the size model's vbytes with each signed transaction's real vsize.
Recipient addresses of four script types are derived from the wallet's own key.
Run from the project root:  .venv/bin/python research/testnet_campaign.py
"""

from __future__ import annotations

import json
import sys
import time
from datetime import UTC, datetime
from math import ceil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
import os  # noqa: E402

os.chdir(ROOT / "backend")  # the app reads backend/.env and data paths relative to backend/

from embit import script  # noqa: E402

from app.algorithms.fees.size_model import estimate_vbytes, evaluate_selection  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.testnet.networks import EMBIT_TEST_PARAMS  # noqa: E402
from app.testnet.schemas import BroadcastResult, TestnetSendRequest  # noqa: E402
from app.testnet.service import LiveTestnetProvider, outpoint, record_broadcast  # noqa: E402

LOG = ROOT / "research" / "results" / "testnet_campaign.jsonl"


def log(entry):
    LOG.parent.mkdir(exist_ok=True)
    with LOG.open("a") as f:
        f.write(json.dumps(entry, default=str) + "\n")
    print(entry.get("shape"), entry.get("model_vbytes"), entry.get("actual_vsize"), entry.get("txid", "")[:16], flush=True)


def confirmed(provider):
    return sorted([u for u in provider.get_wallet_utxos() if u.spendable], key=lambda u: u.value_sat)


def wait_for(provider, n, timeout=900):
    t0 = time.time()
    while time.time() - t0 < timeout:
        coins = confirmed(provider)
        if len(coins) >= n:
            return coins
        time.sleep(10)
    raise RuntimeError(f"Timed out waiting for {n} confirmed coins")


def settle(provider, timeout=900):
    """Wait until every wallet coin is confirmed (no in-flight change)."""
    t0 = time.time()
    while time.time() - t0 < timeout:
        coins = provider.get_wallet_utxos()
        if coins and all(u.spendable for u in coins):
            return coins
        time.sleep(10)
    raise RuntimeError("wallet did not settle")


def fan_out(provider, outputs=12, rate=1.0):
    wallet = provider._require_wallet()
    settle(provider)
    coins = confirmed(provider)
    if sum(u.value_sat for u in coins) // outputs < 2_500:
        outputs = max(2, sum(u.value_sat for u in coins) // 2_500)
    total = sum(u.value_sat for u in coins)
    fee = ceil(estimate_vbytes(coins, output_count=outputs) * rate)
    each = (total - fee) // outputs
    values = [each] * outputs
    values[-1] += total - fee - each * outputs
    signed = wallet.build_fan_out(coins, values)
    provider.client.broadcast(signed.raw_hex)
    model = estimate_vbytes(coins, output_count=outputs)
    result = BroadcastResult(txid=signed.txid, explorer_url=f"{provider.network.explorer_url}/tx/{signed.txid}",
                             algorithm=f"campaign fan-out {outputs}", network=provider.network.key,
                             inputs=[outpoint(u) for u in coins], amount_sat=sum(values), fee_sat=signed.fee_sat,
                             change_sat=0, model_vbytes=model, actual_vsize=signed.vsize,
                             requested_fee_rate_sat_vb=rate, actual_fee_rate_sat_vb=signed.fee_rate_sat_vb,
                             broadcast_at=datetime.now(UTC))
    record_broadcast(provider.settings, result)
    log({"shape": f"{len(coins)}in-{outputs}out fan-out", "n_inputs": len(coins), "n_outputs": outputs, "recipient": "p2wpkh",
         "change": False, **result.model_dump()})


def main():
    provider = LiveTestnetProvider(get_settings())
    wallet = provider._require_wallet()
    pub = wallet.public_key
    addresses = {
        "p2wpkh": wallet.address,
        "p2tr": script.p2tr(pub).address(EMBIT_TEST_PARAMS),
        "p2pkh": script.p2pkh(pub).address(EMBIT_TEST_PARAMS),
        "p2sh": script.p2sh(script.p2wpkh(pub)).address(EMBIT_TEST_PARAMS),
    }
    print(addresses, flush=True)
    settle(provider)
    if len(confirmed(provider)) < 6:
        fan_out(provider, 12)
    plan = []
    for n_in in range(1, 6):
        for rtype in ["p2wpkh", "p2tr", "p2pkh", "p2sh"]:
            plan.append((n_in, rtype, True, 1.0 if n_in % 2 else 2.0))
    for n_in in range(1, 6):
        for rtype in ["p2wpkh", "p2tr"]:
            plan.append((n_in, rtype, False, 1.0))
    for n_in in (6, 7, 8):
        plan.append((n_in, "p2wpkh", True, 3.0))
    done = set()
    if LOG.exists():
        for line in LOG.read_text().splitlines():
            d = json.loads(line)
            if "inputs" in d and "fan-out" not in d.get("shape", ""):
                done.add((len(d["inputs"]) if isinstance(d["inputs"], list) else d["inputs"], d["recipient"], bool(d["change"])))
    for n_in, rtype, with_change, rate in plan:
        if (n_in, rtype, with_change) in done:
            continue
        if len(confirmed(provider)) < n_in + 1:
            fan_out(provider, 12)  # waits for in-flight change to confirm, then re-splits
        coins = wait_for(provider, n_in)
        chosen = coins[-n_in:] if with_change else coins[:n_in]
        total = sum(u.value_sat for u in chosen)
        if with_change:
            amount = 2_000 if rtype == "p2wpkh" else 600
        else:
            fee1 = ceil(estimate_vbytes(chosen, output_count=1) * rate)
            amount = total - fee1 - 120  # leaves no change; ~120 sat slack absorbs output-size drift
        ok, vb, fee, change = evaluate_selection(chosen, amount, rate)
        if not ok:
            print("skip infeasible", n_in, rtype, flush=True)
            continue
        req = TestnetSendRequest(recipient=addresses[rtype], amount_sat=amount, fee_rate_sat_vb=rate,
                                 algorithm=f"campaign {n_in}in {rtype} {'change' if with_change else 'changeless'}",
                                 outpoints=[outpoint(u) for u in chosen], confirm=True)
        try:
            res = provider.send(req)
        except Exception as exc:  # record and continue: a refusal is itself a result
            log({"shape": f"{n_in}in {rtype} change={with_change}", "error": str(exc)})
            continue
        n_out = 2 if res.change_sat > 0 else 1
        log({"shape": f"{n_in}in-{n_out}out {rtype}", "n_inputs": n_in, "n_outputs": n_out, "recipient": rtype,
             "change": res.change_sat > 0, **res.model_dump()})
        time.sleep(2)
    print("campaign complete", flush=True)


if __name__ == "__main__":
    main()
