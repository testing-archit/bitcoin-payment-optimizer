import type { RecipientInfo, BroadcastResult, TestnetPlan, TestnetStatus, TxStatus, BenchmarkResult, ComparisonResult, ExperimentDetail, ExperimentSummary, ModelReport, Recommendation, RouteCandidate, Scenario, UtxoSelection } from "@/types/api";

export const baseUrl = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${baseUrl}/api${path}`, { ...init, headers: { "Content-Type": "application/json", ...init?.headers } });
  } catch {
    throw new Error(`Cannot reach the API at ${baseUrl}. Start the backend with: uvicorn app.main:app --port 8000`);
  }
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    const detail = Array.isArray(payload.detail) ? payload.detail.map((d: { msg: string }) => d.msg).join("; ") : payload.detail;
    throw new Error(detail ?? `Request failed (${response.status})`);
  }
  return response.json() as Promise<T>;
}

const post = (body: unknown): RequestInit => ({ method: "POST", body: JSON.stringify(body) });

export const api = {
  health: () => request<{ status: string; mode: string }>("/health"),
  generateScenario: (payload: Record<string, unknown>) => request<Scenario>("/scenarios/generate", post(payload)),
  scenarios: () => request<Scenario[]>("/scenarios"),
  scenario: (id: string) => request<Scenario>(`/scenarios/${id}`),
  compareUtxos: (scenario: Scenario) => request<{ results: UtxoSelection[] }>("/utxo/compare", post({ utxos: scenario.wallet_utxos, payment_amount_sat: scenario.payment_request.amount_sat, fee_rate_sat_vb: scenario.mempool_state.medium_priority_fee_rate })),
  compareRoutes: (scenario: Scenario) => request<{ routes: RouteCandidate[] }>("/routing/compare", post({ lightning_graph: scenario.lightning_graph, payment_amount_sat: scenario.payment_request.amount_sat, k: 5 })),
  recommend: (scenarioId: string, payment: Record<string, unknown>, mlModelId?: string) => request<Recommendation>("/strategies/recommend", post({ scenario_id: scenarioId, payment, ...(mlModelId ? { ml_model_id: mlModelId } : {}) })),
  compare: (scenarioId: string, staticFee: number, payment?: Record<string, unknown>) => request<ComparisonResult>("/comparison/run", post({ scenario_id: scenarioId, static_fee_rate_sat_vb: staticFee, ...(payment ? { payment } : {}) })),
  benchmark: (seeds: number[], staticFee: number, presets: string[] = []) => request<BenchmarkResult>("/comparison/benchmark", post({ seeds, presets, static_fee_rate_sat_vb: staticFee })),
  generateDataset: (size: number, random_seed: number) => request<{ rows: number; success_rate: number; csv_path?: string }>("/ml/generate-dataset", post({ size, random_seed })),
  trainModels: (synthetic_dataset_size: number, random_seed: number) => request<{ models: ModelReport[]; selected_model_id?: string; selection_reason: string }>("/ml/train", post({ synthetic_dataset_size, random_seed, cross_validation_folds: 3 })),
  models: () => request<ModelReport[]>("/ml/models"),
  runExperiment: (payload: Record<string, unknown>) => request<{ experiment: ExperimentDetail }>("/experiments/run", post(payload)),
  experiments: () => request<ExperimentSummary[]>("/experiments"),
  testnetStatus: () => request<TestnetStatus>("/testnet/status"),
  testnetPlan: (payload: Record<string, unknown>) => request<TestnetPlan>("/testnet/plan", post(payload)),
  testnetSend: (payload: Record<string, unknown>) => request<BroadcastResult>("/testnet/send", post({ ...payload, confirm: true })),
  testnetSplit: (outputs: number) => request<BroadcastResult>("/testnet/split", post({ outputs, confirm: true })),
  testnetTx: (txid: string) => request<TxStatus>(`/testnet/tx/${txid}`),
  testnetHistory: () => request<BroadcastResult[]>("/testnet/history"),
  testnetRecipients: () => request<RecipientInfo[]>("/testnet/recipients"),
  testnetCreateRecipient: (label: string) => request<RecipientInfo>("/testnet/recipients", post({ label })),
  testnetSweepRecipient: (address: string) => request<BroadcastResult>(`/testnet/recipients/${address}/sweep`, post({ confirm: true })),
  testnetDeleteRecipient: async (address: string) => {
    const response = await fetch(`${baseUrl}/api/testnet/recipients/${address}`, { method: "DELETE" });
    if (!response.ok) throw new Error((await response.json().catch(() => ({}))).detail ?? `Request failed (${response.status})`);
  },
};

export const PRESETS: Record<string, string> = {
  low_congestion_high_liquidity: "Calm mempool · deep liquidity",
  low_congestion_low_liquidity: "Calm mempool · thin liquidity",
  high_congestion_high_liquidity: "Congested · deep liquidity",
  high_congestion_low_liquidity: "Congested · thin liquidity",
  small_payment: "Small payment",
  large_payment: "Large payment",
  urgent_payment: "Urgent payment",
  privacy_sensitive_payment: "Privacy-sensitive",
};

export const LAST_SCENARIO_KEY = "paygraph:last-scenario";
export function rememberScenario(id: string) { try { window.localStorage.setItem(LAST_SCENARIO_KEY, id); window.dispatchEvent(new Event("paygraph:scenario")); } catch { /* storage unavailable */ } }
export function recallScenario(): string { try { return window.localStorage.getItem(LAST_SCENARIO_KEY) ?? ""; } catch { return ""; } }

/** Parse "1, 2,3" into unique non-negative integer seeds; returns undefined when the input is invalid. */
export function parseSeeds(text: string): number[] | undefined {
  const parsed = text.split(",").map((x) => x.trim()).filter(Boolean).map(Number);
  if (!parsed.length || parsed.some((x) => !Number.isInteger(x) || x < 0)) return undefined;
  return [...new Set(parsed)];
}
export const SEEDS_ERROR = "Seeds must be a comma-separated list of non-negative whole numbers, e.g. 1,2,3";

export const fmt = {
  sat: (v: number) => `${Math.round(v).toLocaleString()} sat`,
  pct: (v: number, d = 1) => `${(v * 100).toFixed(d)}%`,
  latency: (ms: number) => ms >= 60_000 ? `${(ms / 60_000).toFixed(1)} min` : ms >= 1000 ? `${(ms / 1000).toFixed(2)} s` : `${ms.toFixed(0)} ms`,
  label: (s: string) => s.replaceAll("_", " "),
  hops: (n: number) => `${n} hop${n === 1 ? "" : "s"}`,
};

// Tie-break order when several algorithms return an equally scored route: prefer the
// cost-aware searches over BFS, which only minimises hop count.
const ALGORITHM_PRIORITY = ["paygraph_up", "multipart_mcf", "dijkstra", "min_cost_flow", "k_shortest", "bfs"];
const priority = (algorithm: string) => { const i = ALGORITHM_PRIORITY.findIndex((a) => algorithm.startsWith(a)); return i < 0 ? ALGORITHM_PRIORITY.length : i; };
const ALGORITHM_NAMES: Record<string, string> = { bfs: "BFS (fewest hops)", dijkstra: "Dijkstra", min_cost_flow: "Min-cost flow (single path)", paygraph_up: "PayGraph-UP (uncertainty-priced)", multipart_mcf: "Multi-part payment (MPP)" };
export const algorithmName = (algorithm: string) => { const [base, n] = algorithm.split(":"); return base === "k_shortest" ? `K-shortest #${n}` : ALGORITHM_NAMES[base] ?? base.replaceAll("_", " "); };
export const routePathKey = (r: RouteCandidate) => r.channel_ids.join(">");

export function bestRoute(routes: RouteCandidate[]): RouteCandidate | undefined {
  return routes.filter((r) => r.feasible).sort((a, b) => a.total_route_score - b.total_route_score || priority(a.algorithm) - priority(b.algorithm))[0];
}
