export type Rail = "onchain" | "lightning";

export interface Utxo {
  txid: string;
  output_index: number;
  value_sat: number;
  confirmations: number;
  script_type: string;
  cluster_id: string;
  age_blocks: number;
  privacy_score: number;
  spendable: boolean;
}

export interface MempoolState {
  backlog_vbytes: number;
  congestion_level: "low" | "medium" | "high";
  low_priority_fee_rate: number;
  medium_priority_fee_rate: number;
  high_priority_fee_rate: number;
  fee_rate_distribution: number[];
}

export interface LightningNode { node_id: string; alias?: string; degree: number; centrality?: number; }
export interface LightningChannel { channel_id: string; source: string; target: string; capacity_sat: number; available_liquidity_sat: number; base_fee_msat: number; fee_rate_ppm: number; latency_ms: number; historical_success_rate: number; age_days: number; enabled: boolean; }
export interface LightningGraph { nodes: LightningNode[]; channels: LightningChannel[]; source_node_id: string; target_node_id: string; }
export interface Scenario {
  scenario_id: string; name: string; preset?: string; random_seed: number;
  payment_request: { amount_sat: number; amount_btc: number; urgency: string; target_confirmation_blocks: number };
  wallet_utxos: Utxo[]; mempool_state: MempoolState; lightning_graph: LightningGraph; assumptions: Record<string, unknown>;
}
export interface RouteCandidate { route_id: string; nodes: string[]; channel_ids: string[]; hop_count: number; routing_fee_sat: number; latency_ms: number; minimum_liquidity_sat: number; predicted_success_probability: number; failure_risk: number; total_route_score: number; feasible: boolean; rejection_reason?: string; algorithm: string; runtime_ms: number; parts?: RoutePart[]; }
export interface RoutePart { nodes: string[]; channel_ids: string[]; amount_sat: number; routing_fee_sat: number; success_probability: number; }
export interface Strategy { strategy_id: string; name: string; payment_rail: Rail; selected_utxos: Utxo[]; route?: RouteCandidate; fee_rate_sat_vb?: number; estimated_fee_sat: number; estimated_latency: number; success_probability: number; failure_risk: number; privacy_risk: number; final_score?: number; normalized_cost?: number; normalized_latency?: number; normalized_failure_risk?: number; normalized_privacy_risk?: number; feasible: boolean; rejection_reasons: string[]; explanation: string; pareto_optimal: boolean; rank?: number; }
export interface ModelReport { model_id: string; model_name: string; artifact_path: string; feature_names: string[]; metrics: Record<string, unknown>; random_seed: number; }
export interface ExperimentDetail { experiment_id: string; experiment_type: string; status: string; aggregate_metrics?: Record<string, Record<string, Record<string, number>>>; runs: Array<{ random_seed: number; runtime_ms: number; algorithm_results: Array<{ algorithm_name: string; feasible: boolean; metrics: Record<string, number | string> }> }>; }
export interface ExperimentSummary { experiment_id: string; experiment_type: string; status: string; aggregate_metrics?: Record<string, Record<string, Record<string, number>>>; created_at: string; completed_at?: string; }

export interface ComparisonResult {
  scenario_summary: { scenario_id: string; name: string; preset?: string; random_seed: number; amount_sat: number; congestion_level: string; medium_fee_rate: number; static_fee_rate: number; wallet_utxo_count: number; lightning_node_count: number };
  traditional: Strategy; platform: Strategy | null; candidates_evaluated: number; traditional_pool_rank: number | null; pool_size: number;
  deltas: { fee_saved_sat: number | null; fee_saved_pct: number | null; latency_reduction_pct: number | null; success_gain_pp: number | null; privacy_risk_reduction_pp: number | null };
  traditional_runtime_ms: number; platform_runtime_ms: number; weights: Record<string, number>;
}
export interface BenchmarkRow { preset: string; random_seed: number; congestion_level: string; platform_rail: Rail | null; traditional_fee_sat: number | null; platform_fee_sat: number | null; traditional_latency_ms: number | null; platform_latency_ms: number | null; traditional_success: number | null; platform_success: number | null; traditional_privacy_risk: number | null; platform_privacy_risk: number | null; platform_wins_score: boolean }
export interface BenchmarkResult { rows: BenchmarkRow[]; summary: Record<string, number> }
export interface Recommendation { recommended_strategy: Strategy | null; runner_up_strategies: Strategy[]; pareto_frontier: Strategy[]; rejected_strategies: Strategy[]; all_strategies: Strategy[]; explanation: string; weights: Record<string, number> }
export interface UtxoSelection { algorithm: string; selected_utxos: Utxo[]; estimated_fee_sat: number; estimated_vbytes: number; change_sat: number; privacy_risk: number; runtime_ms: number; nodes_explored: number; feasible: boolean; termination_reason?: string; waste_sat?: number | null; candidate_source?: string | null }

export interface TestNetworkInfo { key: string; name: string; explorer_url: string; faucet_url: string; block_interval_minutes: number }
export interface TestnetStatus { label: string; configured: boolean; network: TestNetworkInfo; setup_hint?: string; address?: string; address_explorer_url?: string; tip_height?: number; confirmed_balance_sat: number; unconfirmed_balance_sat: number; utxos: Utxo[]; mempool_state?: MempoolState }
export interface FeeEstimate { recommended_fee_rate_sat_vb: number; estimated_fee_sat: number; estimated_confirmation_blocks: number; expected_latency_minutes: number; probability_meeting_target: number; confidence: number; reasoning: string; model_label: string }
export interface TestnetPlan { label: string; network: TestNetworkInfo; recipient: string; amount_sat: number; fee_rate_sat_vb: number; fee_rate_source: string; fee_estimate: FeeEstimate; expected_latency_minutes_on_network: number; mempool_state: MempoolState; wallet_utxos: Utxo[]; results: UtxoSelection[]; recommended_algorithm?: string; recommendation_reason: string }
export interface BroadcastResult { label: string; txid: string; explorer_url: string; algorithm: string; network: string; inputs: string[]; amount_sat: number; fee_sat: number; change_sat: number; model_vbytes: number; actual_vsize: number; requested_fee_rate_sat_vb: number; actual_fee_rate_sat_vb: number; broadcast_at: string }
export interface TxStatus { txid: string; confirmed: boolean; block_height?: number; confirmations: number }
export interface RecipientInfo { label: string; address: string; explorer_url: string; confirmed_balance_sat: number; unconfirmed_balance_sat: number; created_at: string }
