# API reference

All endpoints are local REST endpoints under `/api`. Interactive OpenAPI contracts are available at `/docs` when the backend runs. Validation failures return `422` with a concrete `detail`; missing persisted entities return `404`.

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | Local API/database status and safety declaration |
| POST | `/scenarios/generate` | Generate and persist deterministic synthetic scenario |
| GET | `/scenarios`, `/scenarios/{scenario_id}` | List or load saved scenarios |
| GET | `/scenarios/presets` | List supported preset names |
| POST | `/utxo/compare` | Compare all three UTXO selectors on supplied outputs |
| POST | `/fees/estimate` | Dynamic simulation plus optional static baseline |
| POST | `/routing/find` | Find with one selected routing algorithm |
| POST | `/routing/compare` | Compare BFS/Dijkstra/K-shortest/min-cost-flow on one graph |
| POST | `/ml/generate-dataset` | Generate local synthetic labelled CSV data |
| POST | `/ml/train` | Train persisted models with held-out reports, cross-validation, calibration error, permutation importance, and validation-based model selection |
| GET | `/ml/models` | List stored model metadata |
| POST | `/ml/predict` | Predict one precomputed route feature vector |
| POST | `/strategies/recommend` | Generate, normalize, Pareto-mark, rank, and persist strategies |
| POST | `/experiments/run` | Execute bounded repeated-seed fair experiment |
| GET | `/experiments`, `/experiments/{experiment_id}` | Retrieve summaries or detailed run results |
| GET | `/experiments/{experiment_id}/export?format=csv|json` | Export persisted actual metrics |

## Recommendation request

```json
{
  "scenario_id": "generated UUID",
  "payment": {
    "amount_btc": 0.05,
    "urgency": "normal",
    "target_confirmation_blocks": 3,
    "preferred_mode": "auto",
    "optimization_profile": "balanced"
  },
  "custom_weights": null,
  "ml_model_id": null
}
```

The response contains `recommended_strategy`, runner-ups, Pareto candidates, infeasible rejections, all strategies, scenario weights, and a simulation-qualified explanation.

## Experiment request

```json
{
  "experiment_type": "routing",
  "seeds": [1, 2, 3],
  "repetitions": 1,
  "routing_k": 3,
  "scenario": {"preset": "low_congestion_high_liquidity"}
}
```

The `scenario` object accepts the same control fields as scenario generation. Optional lists (`congestion_levels`, `graph_sizes`, `liquidity_levels`, `urgency_levels`, `optimization_profiles`) are cycled deterministically across seeds.

## Traditional vs platform comparison

### `POST /api/comparison/run`

Runs the traditional wallet baseline and the optimizer on one persisted scenario.

```json
{ "scenario_id": "…", "static_fee_rate_sat_vb": 10.0, "payment": null }
```

- `traditional`: `PaymentStrategy` for an on-chain-only wallet using largest-first coin selection at the fixed fee rate.
- `platform`: the optimizer's recommended strategy (same as `/strategies/recommend`).
- `traditional_pool_rank` / `pool_size`: the baseline's rank when it is scored in the same normalised pool as the platform candidates.
- `deltas`: `fee_saved_sat`, `fee_saved_pct`, `latency_reduction_pct`, `success_gain_pp`, `privacy_risk_reduction_pp`. Positive values always mean the platform improved on the baseline.

`404` if the scenario does not exist.

### `POST /api/comparison/benchmark`

```json
{ "seeds": [1, 2, 3], "presets": [], "static_fee_rate_sat_vb": 10.0 }
```

Generates a fresh scenario for each preset × seed (all presets when `presets` is empty), compares both approaches on each, and returns per-scenario `rows` plus a `summary` with mean metrics and per-objective win rates (`fee_win_rate`, `latency_win_rate`, `success_win_rate`, `privacy_win_rate`, `overall_score_win_rate`). Results are not persisted. `422` for unknown presets.

## AI (Gemini, optional)

All endpoints return `503` when `GEMINI_API_KEY` is not configured. The key never leaves the server.

- `GET /api/ai/status` returns `{enabled, text_model, live_model, tts_model}`.
- `POST /api/ai/chat` takes `{messages: [{role: "user"|"assistant", content}], scenario_id?, mode: "chat"|"narrate", static_fee_rate_sat_vb?, client_view?}` and responds with a `text/event-stream` of `data: {"text": ...}` chunks, ending in `data: {"done": true}` (or `{"error": ...}`). When `scenario_id` is given, the server re-runs the comparison and adds a compact JSON context to the system prompt. It returns `404` for an unknown scenario.
- `POST /api/ai/speak` takes `{text}` and returns `{mime_type: "audio/wav", data: <base64>}` (Gemini TTS).
- `WS /api/ai/live?scenario_id=…` is a relay to Gemini Live. The client sends `{type: "audio", data: <base64 PCM16 16 kHz mono>}`, `{type: "text", text}`, or `{type: "audio_end"}`. The server sends `ready`, `audio` (base64 PCM16 24 kHz), `transcript_in`, `transcript_out`, `interrupted`, `turn_complete`, and `error`.
