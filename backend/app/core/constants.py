"""Research defaults shared by simulation and optimization layers."""

SATOSHIS_PER_BTC = 100_000_000
DUST_THRESHOLD_SAT = 546

OPTIMIZATION_WEIGHTS: dict[str, dict[str, float]] = {
    "balanced": {"cost": 0.25, "failure": 0.25, "latency": 0.25, "privacy": 0.25},
    "fee_optimized": {"cost": 0.55, "failure": 0.15, "latency": 0.15, "privacy": 0.15},
    "speed_optimized": {"cost": 0.10, "failure": 0.15, "latency": 0.60, "privacy": 0.15},
    "reliability_optimized": {"cost": 0.10, "failure": 0.60, "latency": 0.15, "privacy": 0.15},
    "privacy_optimized": {"cost": 0.10, "failure": 0.15, "latency": 0.15, "privacy": 0.60},
}

DEFAULT_TRANSACTION_VBYTES: dict[str, int] = {
    "overhead": 11,
    "p2wpkh_input": 68,
    "p2tr_input": 58,
    "p2pkh_input": 148,
    "p2wpkh_output": 31,
    "p2tr_output": 43,
    "p2pkh_output": 34,
    "p2sh_output": 32,
    "p2wsh_output": 43,
}
