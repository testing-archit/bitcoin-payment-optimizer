"""Download per-block fee ranges (min,p10,p25,p50,p75,p90,max sat/vB) from a public mempool instance."""
import json, sys, time, urllib.request
from pathlib import Path
BASE = "https://mempool.emzy.de/api/v1/blocks/"
OUT = Path(__file__).resolve().parents[1] / "data/historical/fees"
WINDOWS = {"halving_2024": 841_016, "ordinals_dec2023": 822_016, "calm_recent": None}
def fetch(h):
    for i in range(4):
        try:
            with urllib.request.urlopen(BASE + str(h), timeout=40) as r: return json.load(r)
        except Exception as e:
            time.sleep(2 + 3 * i); err = e
    raise err
def main():
    tip = int(urllib.request.urlopen("https://mempool.emzy.de/api/blocks/tip/height", timeout=30).read())
    for name, end in WINDOWS.items():
        end = end or tip
        path = OUT / f"blocks_{name}.json"
        if path.exists(): continue
        rows, h = {}, end
        while h > end - 2016:
            for b in fetch(h):
                e = b.get("extras", {})
                rows[b["height"]] = {"height": b["height"], "timestamp": b["timestamp"], "fee_range": e.get("feeRange"),
                                     "median_fee": e.get("medianFee"), "tx_count": b["tx_count"], "weight": b["weight"]}
            h -= 15; time.sleep(0.3)
        data = [rows[k] for k in sorted(rows) if k > end - 2016]
        path.write_text(json.dumps(data)); print(name, len(data), flush=True)
main()
