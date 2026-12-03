"use client";
import { useState } from "react";
import { motion } from "motion/react";
import { Download, FlaskConical, Play } from "lucide-react";
import { api, baseUrl, fmt, parseSeeds, SEEDS_ERROR } from "@/lib/api";
import type { ExperimentDetail } from "@/types/api";
import { AggregateChart } from "./aggregate-chart";
import { StatusMessage } from "./page-header";
import { Button, Card, EmptyState, Segmented } from "./ui";

const TYPES = ["routing", "utxo", "fee", "strategy", "ablation"] as const;
const DESCRIPTIONS: Record<(typeof TYPES)[number], string> = {
  routing: "BFS, Dijkstra, K-shortest and min-cost flow on identical graphs.",
  utxo: "Greedy variants, Branch-and-Bound and the weighted selector on identical wallets.",
  fee: "Dynamic fee estimator against the static fixed-fee baseline.",
  strategy: "The full optimizer under each priority profile.",
  ablation: "Remove one component at a time to measure its contribution.",
};

const stat = (v: number | undefined) => (typeof v === "number" ? Number(v.toPrecision(4)).toLocaleString(undefined, { maximumFractionDigits: 4 }) : "—");

export function ExperimentsWorkbench() {
  const [type, setType] = useState<(typeof TYPES)[number]>("routing");
  const [seeds, setSeeds] = useState("1,2,3,4,5");
  const [experiment, setExperiment] = useState<ExperimentDetail>();
  const [error, setError] = useState<string>();
  const [loading, setLoading] = useState(false);

  async function run() {
    const parsed = parseSeeds(seeds);
    if (!parsed) { setError(SEEDS_ERROR); return; }
    setLoading(true); setError(undefined);
    try {
      setExperiment((await api.runExperiment({ experiment_type: type, seeds: parsed, routing_k: 3 })).experiment);
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to run experiment"); }
    finally { setLoading(false); }
  }
  const aggregates = experiment?.aggregate_metrics ?? {};

  return (
    <div className="stack">
      <Card>
        <div className="toolbar">
          <div className="field" style={{ flex: "2 1 380px" }}>Experiment<Segmented id="exp" options={TYPES} value={type} onChange={setType} /></div>
          <label className="field" style={{ flex: "1 1 180px" }}>Seeds (comma-separated)<input value={seeds} onChange={(e) => setSeeds(e.target.value)} /></label>
          <Button onClick={run} loading={loading}>{!loading && <Play size={16} />}Run experiment</Button>
        </div>
        <motion.p key={type} className="subtle" initial={{ opacity: 0, y: -4 }} animate={{ opacity: 1, y: 0 }} style={{ margin: "12px 0 0" }}>{DESCRIPTIONS[type]}</motion.p>
      </Card>
      <StatusMessage error={error} />
      {loading && <div className="grid-2"><div className="shimmer" style={{ height: 320 }} /><div className="shimmer" style={{ height: 320 }} /></div>}
      {!experiment && !error && !loading && <EmptyState icon={<FlaskConical size={40} />}>Results appear here after the local runs finish. Values are never illustrative stand-ins.</EmptyState>}
      {experiment && !loading && (
        <div className="grid-2">
          <Card className="chart-card">
            <div className="section-title"><h2>Aggregate comparison</h2><span className="tag measured">Measured over {experiment.runs.length} runs</span></div>
            <AggregateChart aggregates={aggregates} />
          </Card>
          <Card delay={0.1}>
            <div className="section-title"><h2>Statistics</h2><a className="btn sm ghost" href={`${baseUrl}/api/experiments/${experiment.experiment_id}/export?format=csv`}><Download size={14} />CSV</a></div>
            <div className="table-wrap" style={{ maxHeight: 360, overflowY: "auto" }}>
              <table><thead><tr><th>Algorithm</th><th>Metric</th><th>Mean</th><th>±95% CI</th></tr></thead>
                <tbody>{Object.entries(aggregates).flatMap(([algorithm, metrics]) => Object.entries(metrics).filter(([m]) => m !== "feasible").slice(0, 5).map(([metric, v]) => ({ algorithm, metric, v }))).map(({ algorithm, metric, v }, i) => (
                  <motion.tr key={`${algorithm}-${metric}`} initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: Math.min(i * 0.02, 0.6) }}>
                    <td>{fmt.label(algorithm)}</td><td className="muted">{fmt.label(metric)}</td><td className="num">{stat(v.mean)}</td><td className="num">{stat(v.confidence_interval_95)}</td>
                  </motion.tr>))}</tbody></table>
            </div>
            <p className="scenario-id" style={{ marginBottom: 0 }}>Experiment {experiment.experiment_id}</p>
          </Card>
        </div>
      )}
    </div>
  );
}
