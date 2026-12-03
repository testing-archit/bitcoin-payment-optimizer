# Experiment methodology

## Reproducibility and fairness

Each seed configures one complete scenario: payment request, UTXO wallet, fee distribution, graph topology, channel liquidity, and channel reliability. The runner executes every algorithm selected for that experiment against that exact scenario before it advances to the next seed.

Consequently, a routing or UTXO comparison does not confuse algorithm differences with different random input states. Repetitions may intentionally reuse a seed to study runtime variance, but scenario-level metrics remain identical by design.

## Experiment types

| Type | Compared outputs |
|---|---|
| `utxo` | Greedy, Branch-and-Bound, weighted optimizer input count, fee, change, privacy, runtime |
| `routing` | BFS, Dijkstra, min-cost flow, K-shortest paths: feasibility, hops, fee, predicted reliability, latency, score, runtime |
| `fee` | Dynamic simulator versus static fee baseline |
| `strategy` | Complete on-chain/Lightning candidates and final rank |
| `ablation` | Full score, no privacy weight, and cost-only baseline |

The router supports an ML-assisted strategy path once a locally trained model artifact is supplied. The default no-model state uses a documented deterministic fallback and does not fail.

## Parameter sweeps

An experiment request may set seed list, repetitions, payment amount range, congestion levels, graph sizes, liquidity levels, urgency values, profile, K-shortest bound, and static baseline rate. Local safeguards reject runs above `MAX_EXPERIMENT_RUNS`.

## Reporting

For each numerical metric and algorithm, aggregate records report count, mean, sample standard deviation, minimum, maximum, median, and a 95% t-interval half-width where more than one result exists. The system does not infer statistical significance or make unsupported improvement claims.

CSV/JSON export contains only persisted run outputs. The dashboard begins blank instead of displaying invented benchmark values.

## Threats to validity

- Synthetic wallets, fee distributions, liquidity, and failure labels are configurable assumptions, not live-network ground truth.
- The vbytes, privacy, confirmation, and min-cost-flow models trade accuracy for controlled repeatability.
- ML evaluation measures generalization to held-out samples from the same synthetic generator; it cannot establish performance on public Lightning data.
- Normalized strategy scores are comparable inside a scenario, not across unrelated scenarios.
