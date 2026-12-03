# Intelligent Bitcoin Payment Optimization — Project Plan

## Purpose and research boundary

This local-first research simulator compares Bitcoin payment strategies under controlled, reproducible conditions. It studies trade-offs among simulated transaction cost, latency, route reliability, and a documented privacy-risk heuristic. It neither stores private keys nor signs, broadcasts, or moves real Bitcoin.

All values produced by a generated scenario are simulated assumptions. ML probabilities are model predictions trained on synthetic labels unless a future, separately identified historical provider is used. Experiment results are measured outputs from the configured simulation; the dashboard must not present illustrative values as experimental conclusions.

## Proposed repository layout

```text
bitcoin-payment-optimizer/
├── backend/
│   ├── app/
│   │   ├── api/routes/          # REST endpoints by research subsystem
│   │   ├── algorithms/          # UTXO, fees, routing, multi-objective methods
│   │   ├── core/                # Configuration, enums, Pydantic API/domain schemas
│   │   ├── database/            # SQLite models, session, repository
│   │   ├── ml/                  # Synthetic data, features, training, calibration
│   │   ├── providers/           # Synthetic providers and future read-only interfaces
│   │   ├── services/            # Optimizer, strategy generator, experiment runner
│   │   ├── simulation/          # Deterministic wallet/mempool/Lightning scenarios
│   │   ├── config.py
│   │   └── main.py
│   └── tests/
├── frontend/
│   ├── app/                     # Next.js App Router pages
│   ├── components/              # Dashboard and visualization components
│   ├── lib/                     # Typed backend client
│   └── types/
├── data/{generated,historical,models,exports}/
├── docs/
├── notebooks/
├── .env.example
├── docker-compose.yml
└── README.md
```

## Architecture

```text
Payment request + deterministic scenario
                │
                ▼
Simulation state (wallet, mempool, Lightning graph)
                │
      ┌─────────┼─────────┐
      ▼         ▼         ▼
 UTXO search  fee model  route search ──► ML reliability prediction
      │         │         │
      └─────────┴─────────┘
                ▼
  Complete on-chain and Lightning strategy candidates
                ▼
 Normalize objectives → Pareto frontier → weighted ranking
                ▼
 Explanation, persisted experiment metrics, visual dashboard
```

The FastAPI service owns deterministic simulation and algorithm execution. SQLite preserves scenarios, models, experiment configurations, per-run results, and aggregate metrics. The Next.js dashboard is only a presentation/client layer: it obtains all metrics from the API and labels simulated versus measured/modelled data explicitly.

Future Bitcoin Core and Lightning integrations are constrained behind read-only provider interfaces. The core services depend on domain schemas rather than an RPC implementation, allowing `SyntheticBitcoinProvider` and `SyntheticLightningProvider` to remain the default.

## Python dependencies

| Dependency | Role |
|---|---|
| FastAPI + Uvicorn | Typed local REST API and development server |
| Pydantic Settings | Request validation and environment configuration |
| SQLAlchemy | SQLite persistence |
| NumPy + pandas | Simulation data and experimental aggregation |
| NetworkX | Lightning graph generation and routing algorithms |
| scikit-learn + joblib | Synthetic ML models, evaluation, persistence |
| SciPy | Optional confidence intervals/statistics |
| pytest + httpx | Algorithm and API verification |

XGBoost is optional. When unavailable, the model comparison service uses `HistGradientBoostingClassifier` and records that fallback in model metadata.

## Frontend dependencies

| Dependency | Role |
|---|---|
| Next.js, React, TypeScript | Responsive local dashboard |
| React Flow | Interactive Lightning graph rendering |
| Recharts | Strategy and benchmark charts |
| Lucide React | Accessible icons |

## SQLite schema

| Table | Persisted data |
|---|---|
| `scenarios` | Deterministic scenario payload, seed, preset, creation time |
| `experiments` | Parameters, lifecycle status, aggregate statistics, export metadata |
| `experiment_runs` | Seed-specific scenario/run state and measured timing |
| `algorithm_results` | Per-algorithm feasibility, metrics, warnings, raw JSON |
| `payment_strategy_results` | Ranked candidate strategies and recommendation metadata |
| `ml_model_metadata` | Model name, feature list, metrics, seed, stored artifact location |

JSON text columns preserve evolving research metrics without compromising relational identifiers and timestamps.

## API contract overview

| Endpoint group | Core contract |
|---|---|
| `GET /api/health` | API/database health and simulator safety declaration |
| `POST /api/scenarios/generate` | Generate and persist a deterministic synthetic scenario |
| `GET /api/scenarios`, `GET /api/scenarios/{id}` | List/load persisted scenarios |
| `POST /api/utxo/compare` | Compare Greedy, Branch-and-Bound, Weighted selection |
| `POST /api/fees/estimate` | Produce a simulated fee/confirmation recommendation |
| `POST /api/routing/find`, `/compare` | Find or compare liquidity-feasible routes |
| `POST /api/ml/generate-dataset`, `/train`, `/predict` | Synthetic ML lifecycle |
| `POST /api/strategies/recommend` | Integrated candidate generation, Pareto set, ranked recommendation |
| `POST /api/experiments/run` | Repeat exactly matched seeded scenarios and persist results |
| `GET /api/experiments/{id}/export` | Export actual stored metrics as CSV or JSON |

Every endpoint returns typed schemas. Invalid amounts, weights, missing scenarios/models, no routes, insufficient funds, time limits, and database errors return explicit structured messages rather than fabricated candidates.

## Implementation phases

1. **Foundation** — repository, configuration, FastAPI, SQLite, models, health endpoint, dashboard shell.
2. **Simulation** — seeded wallet, mempool, Lightning graph, scenario persistence/presets.
3. **UTXO selection** — size/privacy heuristics, Greedy, bounded Branch-and-Bound, weighted objective, tests.
4. **Fee estimation** — configurable size/congestion model, confirmation probability, dynamic/static comparisons.
5. **Routing** — liquidity pruning, BFS/Dijkstra/K-shortest/min-cost flow, timing and route metrics.
6. **ML** — leak-free feature pipeline, synthetic labels, train/validation/test evaluation, persisted calibration.
7. **Integrated optimizer** — complete strategies, normalization, Pareto dominance, priority profiles, explanations.
8. **Experiments** — same-seed comparisons, aggregation, persistence, CSV/JSON export, ablations.
9. **Dashboard** — scenario builder, optimizer, graph, ML, experiments, results, all backed by real API data.
10. **Polish** — test coverage, architecture/algorithm/method/API documentation, local Docker workflow.

## Decisions recorded up front

- Currency values inside algorithms are integer satoshis; Bitcoin amounts are converted at API boundaries.
- Transaction virtual size and privacy score are configurable research approximations, not consensus/privacy guarantees.
- Candidate metric normalization occurs within one scenario, so scores compare strategies from that scenario only.
- Experiment algorithms run against the same generated seed before the next seed to maintain fair comparisons.
- All core randomness uses local `numpy.random.Generator` instances seeded from the scenario/run seed.
