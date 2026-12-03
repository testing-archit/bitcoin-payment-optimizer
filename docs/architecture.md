# Architecture

## Design principles

The platform is local-first, reproducible, and simulation-first. FastAPI provides deterministic calculation and persistence; Next.js only renders API responses. No core simulation service imports Bitcoin Core, LND, private-key material, signing code, or broadcast code. The optional live testnet mode is isolated in `backend/app/testnet/`: it reads a public Esplora explorer, signs with a test-network-only key, and refuses mainnet keys and addresses.

## Layers

| Layer | Responsibility |
|---|---|
| `core/` | Pydantic schemas, enums, constants, and validation |
| `simulation/` | Seeded wallet, mempool, channel graph, and synthetic failure-state generation |
| `algorithms/` | Pure UTXO, fee, routing, normalization, Pareto, and scoring methods |
| `ml/` | Synthetic route data, feature pipeline, model training, held-out evaluation, and prediction |
| `services/` | Candidate composition, recommendation, and fair experiment orchestration |
| `database/` | SQLAlchemy SQLite records and narrowly scoped repositories |
| `api/routes/` | Request validation, status/error translation, and response serialization |
| `providers/` | Read-only interfaces and synthetic adapter implementations |

## Data flow

1. A scenario request enters `scenario_generator` with one `random_seed`.
2. One local NumPy generator drives wallet values, mempool samples, and Lightning topology/channel state.
3. UTXO and routing methods operate on the exact same scenario objects.
4. The strategy generator joins component decisions into full on-chain/Lightning candidates.
5. The optimizer filters infeasible candidates, normalizes metrics within that scenario, calculates Pareto membership, applies weights, and emits a ranked explanation.
6. Experiment runs persist per-seed results before aggregate statistics are derived.

## Persistence

SQLite tables use relational identifiers and timestamps while retaining evolving experimental payloads as JSON text:

- `scenarios`: full seed-replayable Pydantic scenario payload.
- `experiments` and `experiment_runs`: configuration, state, seed, and aggregate/per-run metrics.
- `algorithm_results`: raw measured algorithm metrics and warnings.
- `payment_strategy_results`: strategy recommendation records outside an experiment.
- `ml_model_metadata`: artifact path, feature names, seed, and held-out metrics.

## Integration boundary

`BitcoinDataProvider` exposes only `get_mempool_state`, `get_fee_estimates`, and `get_wallet_utxos`. `LightningDataProvider` exposes only graph/channel/statistic reads. Future adapters can translate RPC data into the same schemas, but the research services never receive credentials or a wallet-signing object.
