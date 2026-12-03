"use client";
import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { Bar, BarChart, CartesianGrid, Cell, Legend, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis } from "recharts";
import { CircleDollarSign, Crown, Sparkles } from "lucide-react";
import { api, fmt } from "@/lib/api";
import type { ModelReport, Recommendation, Scenario, Strategy } from "@/types/api";
import { Metric } from "./metric";
import { StatusMessage } from "./page-header";
import { Button, Card, EmptyState, ScenarioPicker, Segmented, stagger } from "./ui";

export const PROFILES = ["balanced", "fee_optimized", "speed_optimized", "reliability_optimized", "privacy_optimized"] as const;
export type Profile = (typeof PROFILES)[number];

export function StrategyCard({ strategy, maxScore, index }: { strategy: Strategy; maxScore: number; index: number }) {
  const win = strategy.rank === 1;
  return (
    <motion.article layout className={`strategy-card ${win ? "win" : ""}`} initial={{ opacity: 0, y: 20, scale: 0.97 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, scale: 0.95 }} transition={{ delay: index * 0.05, type: "spring", stiffness: 220, damping: 22 }} whileHover={{ y: -4 }}>
      <header>
        <div><h3>{strategy.name}</h3><div style={{ marginTop: 6 }}><span className={`badge rail-${strategy.payment_rail}`} style={{ marginLeft: 0 }}>{strategy.payment_rail}</span>{strategy.pareto_optimal && <span className="badge pareto">Pareto</span>}</div></div>
        <span className="rank">{win ? <Crown size={20} /> : `#${strategy.rank}`}</span>
      </header>
      <div className="kv">
        <span>Fee <b>{fmt.sat(strategy.estimated_fee_sat)}</b></span><span>Latency <b>{fmt.latency(strategy.estimated_latency)}</b></span>
        <span>Success <b>{fmt.pct(strategy.success_probability)}</b></span><span>Privacy risk <b>{fmt.pct(strategy.privacy_risk, 0)}</b></span>
      </div>
      <div>
        <div className="subtle" style={{ display: "flex", justifyContent: "space-between", marginBottom: 4 }}><span>Weighted score (lower wins)</span><span className="num">{strategy.final_score?.toFixed(3)}</span></div>
        <div className="score-bar"><motion.div initial={{ width: 0 }} animate={{ width: `${Math.max(3, ((strategy.final_score ?? 0) / (maxScore || 1)) * 100)}%` }} transition={{ duration: 0.9, delay: 0.2 + index * 0.05 }} /></div>
      </div>
    </motion.article>
  );
}

export function PaymentOptimizer() {
  const [scenario, setScenario] = useState<Scenario>();
  const [amount, setAmount] = useState(100000);
  const [recipient, setRecipient] = useState("p2wpkh");
  const [profile, setProfile] = useState<Profile>("balanced");
  const [models, setModels] = useState<ModelReport[]>([]);
  const [modelId, setModelId] = useState("");
  const [result, setResult] = useState<Recommendation>();
  const [resultProfile, setResultProfile] = useState<Profile>("balanced");
  const requestId = useRef(0);
  const [error, setError] = useState<string>();
  const [loading, setLoading] = useState(false);

  useEffect(() => { api.models().then(setModels).catch(() => undefined); }, []);
  useEffect(() => { if (scenario) setAmount(scenario.payment_request.amount_sat); }, [scenario]);

  async function run(nextProfile = profile) {
    if (!scenario) { setError("Pick or generate a scenario first."); return; }
    const id = ++requestId.current;
    setLoading(true); setError(undefined);
    try {
      const output = await api.recommend(scenario.scenario_id, { amount_sat: amount, urgency: scenario.payment_request.urgency, target_confirmation_blocks: 3, preferred_mode: "auto", optimization_profile: nextProfile, recipient_script_type: recipient }, modelId || undefined);
      // Ignore responses that were overtaken by a newer request (e.g. rapid profile switching).
      if (id === requestId.current) { setResult(output); setResultProfile(nextProfile); }
    }
    catch (cause) { if (id === requestId.current) setError(cause instanceof Error ? cause.message : "Unable to optimize payment"); }
    finally { if (id === requestId.current) setLoading(false); }
  }
  function changeProfile(next: Profile) { setProfile(next); if (result) run(next); }

  const winner = result?.recommended_strategy;
  const feasible = (result?.all_strategies ?? []).filter((s) => s.feasible).sort((a, b) => (a.rank ?? 99) - (b.rank ?? 99));
  const maxScore = Math.max(...feasible.map((s) => s.final_score ?? 0), 0.001);
  const w = result?.weights ?? {};
  const contributions = feasible.map((s) => ({
    name: s.name.replace("Lightning ", "⚡ ").replace("On-chain ", "⛓ ").slice(0, 26),
    Cost: +((s.normalized_cost ?? 0) * (w.cost ?? 0)).toFixed(3),
    Failure: +((s.normalized_failure_risk ?? 0) * (w.failure ?? 0)).toFixed(3),
    Latency: +((s.normalized_latency ?? 0) * (w.latency ?? 0)).toFixed(3),
    Privacy: +((s.normalized_privacy_risk ?? 0) * (w.privacy ?? 0)).toFixed(3),
  }));
  const scatter = feasible.map((s) => ({ x: Math.max(s.estimated_fee_sat, 0.1), y: +(s.failure_risk * 100).toFixed(2), z: s.rank === 1 ? 400 : 160, name: s.name, pareto: s.pareto_optimal, win: s.rank === 1 }));

  return (
    <div className="stack">
      <ScenarioPicker onLoad={setScenario} />
      <Card delay={0.05}>
        <div className="toolbar">
          <label className="field" style={{ flex: "0 1 180px" }}>Payment (sat)<input type="number" value={amount} onChange={(e) => setAmount(Number(e.target.value))} /></label>
          <label className="field" style={{ flex: "0 1 200px" }} title="The recipient's address type changes the transaction size: a Taproot output is 12 vB larger than SegWit.">Recipient address<select value={recipient} onChange={(e) => setRecipient(e.target.value)}><option value="p2wpkh">SegWit (bc1q…)</option><option value="p2tr">Taproot (bc1p…)</option><option value="p2pkh">Legacy (1…)</option><option value="p2sh">Script hash (3…)</option></select></label>
          <label className="field" style={{ flex: "0 1 220px" }}>Reliability model<select value={modelId} onChange={(e) => setModelId(e.target.value)}><option value="">Deterministic fallback</option>{models.map((m) => <option value={m.model_id} key={m.model_id}>{m.model_name} · {m.model_id.slice(0, 6)}</option>)}</select></label>
          <div className="field" style={{ flex: "2 1 420px" }}>Priority profile<Segmented id="profile" options={PROFILES} value={profile} onChange={changeProfile} /></div>
          <Button onClick={() => run()} loading={loading}>{!loading && <Sparkles size={16} />}Optimize</Button>
        </div>
      </Card>
      <StatusMessage error={error} />
      {!result && !error && <EmptyState icon={<CircleDollarSign size={40} />}>Run the optimizer to rank every on-chain and Lightning strategy. Switch profiles afterwards to see the ranking re-order live.</EmptyState>}
      {result && (
        <>
          <AnimatePresence mode="wait">
            <motion.section key={(winner?.strategy_id ?? "none") + resultProfile} className="card card-glow reco" initial={{ opacity: 0, scale: 0.98, y: 10 }} animate={{ opacity: 1, scale: 1, y: 0 }} exit={{ opacity: 0, scale: 0.98 }} transition={{ type: "spring", stiffness: 180, damping: 20 }}>
              <div>
                <span className="kicker"><Crown size={14} />Recommended · {fmt.label(resultProfile)}</span>
                <h2>{winner?.name ?? "No feasible strategy"}</h2>
                <p>{result.explanation}</p>
              </div>
              {winner && (
                <motion.div className="metric-grid" style={{ gridTemplateColumns: "repeat(2, minmax(0,1fr))" }} variants={stagger} initial="hidden" animate="show">
                  <Metric label="Fee" numeric={winner.estimated_fee_sat} format={(v) => fmt.sat(v)} accent />
                  <Metric label="Latency" value={fmt.latency(winner.estimated_latency)} />
                  <Metric label="Success" numeric={winner.success_probability * 100} format={(v) => `${v.toFixed(1)}%`} />
                  <Metric label="Score" numeric={winner.final_score ?? 0} format={(v) => v.toFixed(3)} />
                </motion.div>
              )}
            </motion.section>
          </AnimatePresence>
          <div className="grid-2">
            <Card className="chart-card" delay={0.1}>
              <div className="section-title"><h2>Cost vs failure risk</h2><span className="tag measured">Pareto frontier in violet</span></div>
              <ResponsiveContainer width="100%" height={290}>
                <ScatterChart margin={{ top: 10, right: 16, bottom: 10, left: -6 }}>
                  <CartesianGrid stroke="rgba(148,170,205,.1)" />
                  <XAxis type="number" dataKey="x" name="Fee" unit=" sat" scale="log" domain={["auto", "auto"]} tick={{ fill: "#7c889c", fontSize: 11 }} />
                  <YAxis type="number" dataKey="y" name="Failure" unit="%" tick={{ fill: "#7c889c", fontSize: 11 }} />
                  <ZAxis dataKey="z" range={[80, 420]} />
                  <Tooltip cursor={{ strokeDasharray: "3 3" }} formatter={(v: number, n: string) => [n === "Fee" ? fmt.sat(v) : `${v}%`, n]} labelFormatter={() => ""} />
                  <Scatter data={scatter} animationDuration={1200}>
                    {scatter.map((d, i) => <Cell key={i} fill={d.win ? "#f7931a" : d.pareto ? "#9b7bff" : "#51607a"} stroke={d.win ? "#ffd84d" : "none"} strokeWidth={2} />)}
                  </Scatter>
                </ScatterChart>
              </ResponsiveContainer>
            </Card>
            <Card className="chart-card" delay={0.15}>
              <div className="section-title"><h2>What drives each score</h2><span className="tag measured">Weighted, normalised</span></div>
              <ResponsiveContainer width="100%" height={290}>
                <BarChart data={contributions} layout="vertical" margin={{ left: 10, right: 10 }}>
                  <CartesianGrid stroke="rgba(148,170,205,.08)" horizontal={false} />
                  <XAxis type="number" tick={{ fill: "#7c889c", fontSize: 10 }} />
                  <YAxis type="category" dataKey="name" width={150} tick={{ fill: "#b4bfd1", fontSize: 10 }} />
                  <Tooltip cursor={{ fill: "rgba(247,147,26,.05)" }} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Bar dataKey="Cost" stackId="a" fill="#f7931a" animationDuration={900} />
                  <Bar dataKey="Failure" stackId="a" fill="#9b7bff" animationDuration={900} animationBegin={150} />
                  <Bar dataKey="Latency" stackId="a" fill="#3de0ff" animationDuration={900} animationBegin={300} />
                  <Bar dataKey="Privacy" stackId="a" fill="#ffd84d" radius={[0, 5, 5, 0]} animationDuration={900} animationBegin={450} />
                </BarChart>
              </ResponsiveContainer>
            </Card>
          </div>
          <Card delay={0.2}>
            <div className="section-title"><h2>Ranked candidates</h2><span className="tag measured">{feasible.length} feasible · {result.rejected_strategies.length} rejected</span></div>
            <motion.div className="strategy-cards" layout>
              <AnimatePresence>{feasible.map((s, i) => <StrategyCard key={s.name} strategy={s} maxScore={maxScore} index={i} />)}</AnimatePresence>
            </motion.div>
            {result.rejected_strategies.length > 0 && (
              <details style={{ marginTop: 16 }}><summary className="subtle" style={{ cursor: "pointer" }}>Rejected strategies ({result.rejected_strategies.length})</summary>
                <ul className="subtle">{result.rejected_strategies.map((s) => <li key={s.strategy_id}><b>{s.name}</b>: {s.rejection_reasons.join("; ")}</li>)}</ul>
              </details>
            )}
          </Card>
        </>
      )}
    </div>
  );
}
