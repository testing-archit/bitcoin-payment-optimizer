# Intelligent Bitcoin Payment Optimization

A local-first B.Tech CSE research simulator for experimentally comparing simulated Bitcoin payment strategies. It generates reproducible wallet, mempool, and Lightning Network states; evaluates multiple algorithms; and ranks feasible strategies across cost, latency, predicted reliability, and a labelled privacy-risk heuristic.

> **Research and safety disclaimer:** This project is experimental software, not financial advice. Its core implementation only uses synthetic/replayed simulation data. An optional **live testnet mode** (see below) signs and broadcasts real transactions on Bitcoin *test networks only*: it refuses mainnet keys and mainnet addresses, and it never handles coins with monetary value.

## Research question

The system investigates **how algorithm performance changes with wallet structure, fee congestion, Lightning liquidity, payment size, and user priorities**. It does not claim that one algorithm is universally best.

The dashboard labels four different classes of data:

- **Simulated input assumptions** — seeded wallet, mempool, and channel state.
- **Model predictions** — route-success probabilities from a synthetic-data ML model or deterministic fallback.
- **Measured algorithm outputs** — costs, paths, selected UTXOs, and execution times produced during a run.
- **Aggregate experimental statistics** — descriptive metrics computed from persisted repeated runs.

## Features

- Deterministic scenario generator with `random_seed`, eight presets, synthetic UTXOs, fee markets, and usable Lightning graph topologies.
- Greedy, bounded Branch-and-Bound, and normalized weighted UTXO selection.
- **Waste-aware selection (v2)**: scores Bitcoin Core's candidates (BnB, Knapsack, SRD, CoinGrinder) together with PayGraph's own, by Core's waste metric plus a change-privacy cost in satoshis. It consolidates small coins when fees are low and prefers changeless transactions (`app/algorithms/utxo/waste_aware.py`, `core_suite.py`).
- **Consolidation advisor**: `POST /api/utxo/consolidation-advice` says whether fees are low enough to sweep small coins, and what that costs now versus later at the median and 90th-percentile rates.
- **Recipient-aware sizing**: payments to Taproot, legacy and P2SH addresses are sized correctly; a Taproot output is 12 vB larger than SegWit, as measured on the test network.
- Configurable transaction-vbytes approximation, dynamic fee estimator, confirmation probability model, and static-fee baseline.
- **Economy fee mode**: `POST /api/fees/recent-window` gives a cost-first estimate from recent block history (a quantile of recent inclusion rates), cheaper but less reliable than the dynamic estimate.
- Liquidity-filtered BFS, normalized-cost Dijkstra, K-shortest, and aggregate-unit min-cost-flow routing.
- **PayGraph-UP routing (v2)**: Dijkstra on fee + attempt cost × (−ln success probability), both in satoshis, replacing the non-additive normalized blend.
- **Multi-part payments (v2)**: splits a Lightning payment over up to 8 paths by min-cost flow, so payments larger than any single path's liquidity can still succeed.
- Synthetic route dataset creation; Logistic Regression, Random Forest, and XGBoost-or-HistGradientBoosting model comparison with held-out metrics.
- ML reliability diagnostics include shuffled cross-validation, Brier/ECE calibration metrics, permutation feature importance, and validation-only model selection.
- Multi-objective normalization, Pareto frontier detection, configurable priority profiles, and explanations.
- Fair repeated-seed UTXO, routing, fee, strategy, and ablation experiments with SQLite persistence and CSV/JSON export.
- **Traditional vs PayGraph comparison**: a conventional wallet baseline (on-chain only, largest-first coin selection, fixed fee rate) is run head-to-head against the optimizer on the identical scenario, plus a cross-preset benchmark with win rates.
- **Guided demo / presentation mode**: a nine-slide, keyboard-driven walkthrough (← → / Space, `P` autoplay, `F` fullscreen) that runs the whole pipeline live.
- **Gemini AI layer** (optional, server-side key):
  - **Copilot**: floating chat on every page (⌘K) with page-aware suggestions and streaming answers grounded in your latest scenario.
  - **AI narrator**: generates a spoken-style explanation of each demo slide and the showdown verdict, with a **Speak** button using Gemini TTS.
  - **Gemini 3.8 Live voice mode**: real-time spoken conversation with interruption support, proxied over a WebSocket.
- Animated Next.js dashboard (Framer Motion): coin-selection visualisations, fee-market histograms, a Lightning graph with hop-by-hop payment packets, Pareto scatter plots, score breakdowns, calibration curves, and experiment charts with 95% CIs.

## Architecture

```text
Payment request + seeded scenario
              │
     wallet / mempool / channel graph
              │
   ┌──────────┼──────────┐
   │          │          │
UTXO search fee model route search → ML reliability estimate
   └──────────┴──────────┘
              │
 candidate on-chain and Lightning strategies
              │
 normalise → Pareto frontier → weighted ranking → explanation
```

See [the architecture document](docs/architecture.md) for boundaries and persistence details.

## Repository layout

```text
backend/       FastAPI service, SQLite persistence, simulation, algorithms, ML, tests
frontend/      Next.js dashboard with React Flow and Recharts
data/          Generated datasets, model artifacts, experiment exports (ignored by Git)
docs/          Architecture, algorithm, methodology, and API reference
notebooks/     Optional exploratory-analysis notebook
PROJECT_PLAN.md  Architecture and implementation record created before coding
```

## Installation

### Backend

Requires Python 3.12 or later.

```bash
cd backend
python -m venv ../.venv
source ../.venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Open `http://localhost:8000/docs` for generated OpenAPI documentation. The SQLite database defaults to `backend/bitcoin_optimizer.db` when the backend is started from `backend/`.

### Frontend

Requires Node.js 20 or later.

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`. Copy `.env.example` to `.env` at project root if local defaults need changing. Set `NEXT_PUBLIC_API_URL` in `frontend/.env.local` when the API is not on `http://localhost:8000`.

### AI features (optional)

Create `backend/.env` (git-ignored) with:

```bash
GEMINI_API_KEY=your-key
# optional overrides
GEMINI_TEXT_MODEL=gemini-3.8-flash
GEMINI_LIVE_MODEL=gemini-3.8-live
GEMINI_TTS_MODEL=gemini-3.8-flash-tts
```

Restart the API. The key is only read by the backend: the browser talks to `/api/ai/*`, and the backend proxies requests to Gemini. Before answering, the backend re-runs the traditional-vs-platform comparison for the current scenario and passes the measured numbers to the model, so answers use simulator output rather than invented figures. Voice mode needs microphone permission, which `localhost` allows. Without a key, the rest of the app works normally and the AI panels show a "disabled" notice.

### Docker

```bash
docker compose up --build
```

## Demonstration flow

**Fastest path for a presentation:** open **Guided demo**, pick a market condition (for example *Congested · deep liquidity*), press **Start presentation**, and step through the slides with the arrow keys. Then open **Traditional vs Ours**, press **Run showdown**, and finish with **Run benchmark**.

The traditional baseline is deliberately simple and documented in `backend/app/services/traditional_comparison.py`. Its fixed fee rate is adjustable with a slider, so you can show that the platform's advantage comes from adapting to the market rather than from a strawman fee.

Detailed walkthrough:

1. Open **Scenario builder** and generate seed `42`.
2. In **Payment optimizer**, the latest scenario is preselected. Run the `balanced` profile.
3. Inspect selected strategies, normalized score, Pareto marker, and explanation.
4. Switch the profile to `reliability_optimized`. The ranking re-orders live, and a different recommendation may be selected.
5. Use **Lightning routing** to inspect the graph and choose route alternatives.
6. Train synthetic ML models in **ML models**; their evaluation remains labelled as synthetic.
7. Run a routing benchmark for seeds `1,2,3`, then export the recorded CSV.

## Running tests

```bash
cd backend
pytest
```

Tests cover deterministic simulation, UTXO edge cases and fee accounting, routing liquidity/path cases, fee behavior, ML train/predict lifecycle, multi-objective scoring, optimizer integration, and experiment export.

## Example API workflow

```bash
curl -X POST http://localhost:8000/api/scenarios/generate \
  -H 'Content-Type: application/json' \
  -d '{"preset":"low_congestion_high_liquidity","random_seed":42}'

curl -X POST http://localhost:8000/api/experiments/run \
  -H 'Content-Type: application/json' \
  -d '{"experiment_type":"routing","seeds":[1,2,3],"routing_k":3}'
```

For full endpoint contracts, see [docs/api.md](docs/api.md). Mathematical assumptions are described in [docs/algorithms.md](docs/algorithms.md), and fair-comparison rules are in [docs/experiment_methodology.md](docs/experiment_methodology.md).

## Live testnet mode

The **Live testnet** page runs the same UTXO selectors on real test-network coins. The fee rate comes from the dynamic estimator applied to the live mempool. You approve one selection, and then the backend signs and broadcasts it.

Setup (one time):

```bash
cd backend
pip install -r requirements.txt           # adds embit (signing library)
python -m app.testnet.keygen              # writes TESTNET_WALLET_WIF to backend/.env, prints the address
```

Fund the printed `tb1…` address at https://faucet.mutinynet.com, then restart the API. For a better demo, press **Split into 8 coins** once so the selectors have several coins to choose between.

**Choosing a recipient.** Under **Send to** you have three options:

- **Demo recipient:** wallets the app generates for you (**Generate recipient**, with a label). Their keys stay on the backend in `data/generated/testnet_recipients.json` (git-ignored, owner-only permissions) and are never sent to the browser. **Return** sends a recipient's coins back to the main wallet, so the faucet coins can be reused.
- **Any address:** any test-network address, such as a friend's wallet, another project or a faucet return address.
- **My wallet:** a self-payment. Only the fee is spent.

| Setting (`backend/.env`) | Default | Purpose |
|---|---|---|
| `TESTNET_NETWORK` | `mutinynet` | `mutinynet` (30 s blocks), `signet`, or `testnet4` |
| `TESTNET_ESPLORA_URL` | per network | Override the explorer API |
| `TESTNET_MAX_SEND_SAT` | `5000000` | Per-payment cap |
| `TESTNET_MAX_FEE_RATE_SAT_VB` | `100` | Fee-rate cap |
| `TESTNET_MAX_FEE_SAT` | `100000` | Absolute fee cap |

Safety guarantees (`backend/app/testnet/wallet.py`, `service.py`):

- Only WIF keys with the test-network prefix load. Only `tb1…`/`m…`/`n…`/`2…` recipients are accepted.
- Broadcast requires `confirm=true`, re-fetches the wallet, and spends only the exact coins that were approved, and only if they are confirmed.
- Every broadcast records the size-model estimate against the real signed vsize in `data/generated/testnet_transactions.jsonl`. This is a measured check of the simulator's fee model.

Known simplifications: this is a single-key, single-address wallet, so change returns to the same address (address reuse) and the privacy heuristic is correspondingly low. Lightning is still simulated.

## Data-provider interfaces

`BitcoinDataProvider` and `LightningDataProvider` define read-only boundaries. The synthetic providers power the simulation. `LiveTestnetProvider` (`app/testnet/service.py`) implements `BitcoinDataProvider` against a public Esplora explorer. Signing lives only in `app/testnet`.
