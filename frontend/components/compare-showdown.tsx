"use client";
import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { Bar, BarChart, CartesianGrid, Legend, PolarAngleAxis, PolarGrid, PolarRadiusAxis, Radar, RadarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { BarChart3, CheckCircle2, Clock, Coins, Loader2, Play, ShieldCheck, Swords, Trophy, WalletCards, Zap } from "lucide-react";
import { api, fmt, parseSeeds, PRESETS, SEEDS_ERROR } from "@/lib/api";
import type { BenchmarkResult, ComparisonResult, Scenario, Strategy } from "@/types/api";
import { AnimatedNumber, Button, Card, HBar, Reveal, ScenarioPicker, WinRing } from "./ui";
import { StatusMessage } from "./page-header";
import { AiNarrator } from "./ai/narrator";

const TRAD_STEPS = ["Sort wallet coins largest-first", "Apply hard-coded fee rate", "Build on-chain transaction", "Wait for confirmation blocks"];
const PLAT_STEPS = ["Read mempool pressure & fee histogram", "Search coin sets (Greedy · B&B · Weighted)", "Search Lightning routes (4 algorithms + K-shortest)", "Predict route reliability", "Pareto filter across 4 objectives", "Rank by weighted profile score"];

// Progress is tagged with the run it belongs to, so a new run never sees the previous run's
// completed count (which would end the new animation before it starts).
function useSequence(total: number, runKey: number, interval: number) {
  const [progress, setProgress] = useState({ runKey: 0, done: 0 });
  useEffect(() => {
    if (!runKey) return;
    let count = 0;
    const id = setInterval(() => { count += 1; setProgress({ runKey, done: count }); if (count >= total) clearInterval(id); }, interval);
    return () => clearInterval(id);
  }, [runKey, total, interval]);
  return progress.runKey === runKey ? progress.done : 0;
}

function Steps({ steps, done, lane }: { steps: string[]; done: number; lane: "trad" | "plat" }) {
  return (
    <div className="steps">
      {steps.map((step, i) => {
        const state = i < done ? "done" : i === done ? "active" : "";
        return (
          <motion.div key={step} className={`step ${state}`} initial={{ opacity: 0, x: lane === "trad" ? -14 : 14 }} animate={{ opacity: i <= done ? 1 : 0.45, x: 0 }} transition={{ delay: i * 0.04 }}>
            <span className="dot">{i < done ? (lane === "trad" ? "•" : "✓") : i === done ? <Loader2 size={12} style={{ animation: "spin .8s linear infinite" }} /> : i + 1}</span>
            {step}
          </motion.div>
        );
      })}
    </div>
  );
}

function BlockRace({ blocks, label }: { blocks: number; label: string }) {
  const includedAt = Math.max(1, Math.ceil(blocks));
  const total = Math.min(12, includedAt + 2);
  const [mined, setMined] = useState(0);
  useEffect(() => {
    setMined(0);
    const id = setInterval(() => setMined((m) => (m >= total ? m : m + 1)), 420);
    return () => clearInterval(id);
  }, [total]);
  return (
    <div>
      <div className="subtle" style={{ marginBottom: 6, display: "flex", alignItems: "center", gap: 6 }}><Clock size={13} />{label}</div>
      <div className="chain">
        {Array.from({ length: total }).map((_, i) => (
          <motion.div key={i} className={`block ${i < mined ? (i + 1 === includedAt ? "mine-tx" : "mined") : ""}`} initial={{ scale: 0.6, opacity: 0 }} animate={{ scale: i < mined ? 1 : 0.85, opacity: i < mined ? 1 : 0.35 }} transition={{ type: "spring", stiffness: 300, damping: 18 }}>
            {i + 1 === includedAt && i < mined ? "TX" : `+${i + 1}`}
          </motion.div>
        ))}
      </div>
    </div>
  );
}

function LightningRace({ hops, label }: { hops: number; label: string }) {
  return (
    <div>
      <div className="subtle" style={{ marginBottom: 6, display: "flex", alignItems: "center", gap: 6 }}><Zap size={13} />{label}</div>
      <div className="bolt-track">
        <div className="bolt-line" />
        {Array.from({ length: hops + 1 }).map((_, i) => <motion.span key={i} className="bolt-node" animate={{ scale: [1, 1.5, 1] }} transition={{ duration: 0.9, repeat: Infinity, delay: (i / (hops + 1)) * 0.9, repeatDelay: 0.3 }} />)}
        <motion.span className="bolt-packet" initial={{ left: "0%" }} animate={{ left: ["0%", "96%"] }} transition={{ duration: 0.9, repeat: Infinity, ease: "easeInOut", repeatDelay: 0.3 }} />
      </div>
    </div>
  );
}

function Settlement({ strategy }: { strategy: Strategy }) {
  if (strategy.payment_rail === "lightning") return <LightningRace hops={strategy.route?.hop_count ?? 2} label={`Lightning · ${strategy.route ? fmt.hops(strategy.route.hop_count) : "? hops"} · ${fmt.latency(strategy.estimated_latency)}`} />;
  const blocks = strategy.estimated_latency / 600_000;
  return <BlockRace blocks={blocks} label={`On-chain · ~${blocks.toFixed(1)} blocks · ${fmt.latency(strategy.estimated_latency)}`} />;
}

function LaneMetrics({ s }: { s: Strategy }) {
  return (
    <motion.div className="lane-metrics" initial="hidden" animate="show" variants={{ hidden: {}, show: { transition: { staggerChildren: 0.08 } } }}>
      {[
        { l: "Fee", v: s.estimated_fee_sat, f: (v: number) => fmt.sat(v) },
        { l: "Settlement", v: s.estimated_latency, f: (v: number) => fmt.latency(v) },
        { l: "Success", v: s.success_probability * 100, f: (v: number) => `${v.toFixed(1)}%` },
        { l: "Privacy risk", v: s.privacy_risk * 100, f: (v: number) => `${v.toFixed(0)}%` },
      ].map((m) => (
        <motion.dl key={m.l} className="metric" variants={{ hidden: { opacity: 0, y: 10 }, show: { opacity: 1, y: 0 } }}>
          <dt>{m.l}</dt><dd><AnimatedNumber value={m.v} format={m.f} /></dd>
        </motion.dl>
      ))}
    </motion.div>
  );
}

function Delta({ label, icon, value, unit, goodDirection, sub, delay }: { label: string; icon: React.ReactNode; value: number | null; unit: string; goodDirection: "down" | "up"; sub: string; delay: number }) {
  const good = value !== null && value >= 0;
  const tone = value === null ? "neutral" : good ? "good" : "bad";
  const arrow = good ? (goodDirection === "down" ? "↓" : "↑") : (goodDirection === "down" ? "↑" : "↓");
  const digits = value !== null && Math.abs(value) >= 99.95 && Math.abs(value) < 100 ? 2 : 1;
  return (
    <motion.div className={`delta ${tone}`} initial={{ opacity: 0, y: 20, scale: 0.96 }} animate={{ opacity: 1, y: 0, scale: 1 }} transition={{ delay, type: "spring", stiffness: 200, damping: 20 }}>
      <div className="label">{icon}{label}</div>
      <div className="big">{value === null ? "—" : <AnimatedNumber value={Math.abs(value)} format={(v) => `${arrow} ${v.toFixed(digits)}${unit}`} />}</div>
      <span>{sub}</span>
    </motion.div>
  );
}

function radarData(t: Strategy, p: Strategy) {
  const lowerBetter = (a: number, b: number) => { const best = Math.min(a, b); return [a, b].map((x) => (x <= 0 ? 100 : Math.round((Math.max(best, 1e-9) / x) * 100))); };
  const logBetter = (a: number, b: number) => { const lo = Math.max(1, Math.min(a, b)); const hi = Math.max(a, b, 1); const span = Math.log10(hi / lo) || 1; return [a, b].map((x) => Math.round(100 - (Math.log10(Math.max(x, 1) / lo) / span) * 85)); };
  const [tc, pc] = lowerBetter(t.estimated_fee_sat, p.estimated_fee_sat);
  const [tl, pl] = logBetter(t.estimated_latency, p.estimated_latency);
  return [
    { axis: "Low cost", Traditional: tc, PayGraph: pc },
    { axis: "Speed", Traditional: tl, PayGraph: pl },
    { axis: "Reliability", Traditional: Math.round(t.success_probability * 100), PayGraph: Math.round(p.success_probability * 100) },
    { axis: "Privacy", Traditional: Math.round((1 - t.privacy_risk) * 100), PayGraph: Math.round((1 - p.privacy_risk) * 100) },
  ];
}

export function CompareShowdown() {
  const [scenario, setScenario] = useState<Scenario>();
  const [staticFee, setStaticFee] = useState(10);
  const [result, setResult] = useState<ComparisonResult>();
  const [running, setRunning] = useState(false);
  const [runKey, setRunKey] = useState(0);
  const [error, setError] = useState<string>();
  const [runFee, setRunFee] = useState(staticFee);
  const tradDone = useSequence(TRAD_STEPS.length, runKey, 520);
  const platDone = useSequence(PLAT_STEPS.length, runKey, 330);
  const animationDone = tradDone >= TRAD_STEPS.length && platDone >= PLAT_STEPS.length;
  const revealed = !!result && animationDone;
  const resultsRef = useRef<HTMLDivElement>(null);

  useEffect(() => { if (animationDone && running) setRunning(false); }, [animationDone, running]);
  useEffect(() => {
    if (!revealed) return;
    const id = setTimeout(() => resultsRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 250);
    return () => clearTimeout(id);
  }, [revealed, runKey]);

  const latestRun = useRef(0);
  latestRun.current = runKey;

  async function run(target = scenario) {
    if (!target) return;
    const key = runKey + 1;
    setError(undefined); setResult(undefined); setRunning(true); setRunKey(key); setRunFee(staticFee);
    try {
      const output = await api.compare(target.scenario_id, staticFee);
      if (latestRun.current === key) setResult(output);
    }
    catch (cause) { setError(cause instanceof Error ? cause.message : "Comparison failed"); setRunning(false); }
  }

  const t = result?.traditional; const p = result?.platform; const d = result?.deltas;
  const started = running || !!result;

  return (
    <div className="stack">
      <ScenarioPicker onLoad={setScenario} actionLabel="Run showdown" onAction={(s) => run(s)} actionLoading={running} />
      <Card delay={0.05}>
        <div className="toolbar" style={{ alignItems: "center" }}>
          <label className="field" style={{ flex: "2 1 280px" }}>Traditional wallet fixed fee rate <span className="hint">{staticFee} sat/vB</span>
            <input type="range" min={1} max={60} value={staticFee} onChange={(e) => setStaticFee(Number(e.target.value))} />
          </label>
          {scenario && (
            <div className="subtle" style={{ flex: "3 1 320px" }}>
              Scenario mempool is <b style={{ color: "var(--btc-2)" }}>{scenario.mempool_state.congestion_level}</b> congestion. Market rates are {scenario.mempool_state.low_priority_fee_rate} / {scenario.mempool_state.medium_priority_fee_rate} / {scenario.mempool_state.high_priority_fee_rate} sat/vB (low / med / high). Payment amount is {scenario.payment_request.amount_sat.toLocaleString()} sat.
            </div>
          )}
        </div>
      </Card>
      <StatusMessage error={error} />

      {!started && (
        <motion.div className="empty" initial={{ opacity: 0 }} animate={{ opacity: 1 }}>
          <motion.div animate={{ rotate: [0, -8, 8, 0] }} transition={{ duration: 2.5, repeat: Infinity }}><Swords size={44} /></motion.div>
          <div><h3 style={{ color: "var(--ink)", marginBottom: 6 }}>Ready for the head-to-head</h3>Both approaches run on the <b>identical</b> simulated wallet, mempool and Lightning graph.</div>
          <Button className="lg" onClick={() => run()} disabled={!scenario}><Play size={16} />Run showdown</Button>
        </motion.div>
      )}

      {started && (
        <div className="vs-grid" key={`lanes-${runKey}`}>
          <motion.div className="lane trad" initial={{ opacity: 0, x: -40 }} animate={{ opacity: 1, x: 0 }} transition={{ type: "spring", stiffness: 120, damping: 18 }}>
            <div className="lane-head"><div className="icon"><WalletCards size={20} /></div><div><h2>Traditional wallet</h2><p>On-chain only · largest-first · fixed {started ? runFee : staticFee} sat/vB</p></div></div>
            <Steps steps={TRAD_STEPS} done={tradDone} lane="trad" />
            <AnimatePresence>{revealed && t && (
              <motion.div initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} style={{ display: "grid", gap: 14 }}>
                {t.feasible ? <><Settlement strategy={t} /><LaneMetrics s={t} /><div className="subtle">Ranks <b>#{result?.traditional_pool_rank}</b> of {result?.pool_size} when scored in the same pool.</div></> : <p className="message error">{t.rejection_reasons.join("; ")}</p>}
              </motion.div>
            )}</AnimatePresence>
          </motion.div>
          <div className="vs-divider"><motion.div className="vs-badge" animate={{ rotate: running ? 360 : 0, scale: running ? [1, 1.12, 1] : 1 }} transition={{ rotate: { duration: 1.2, repeat: running ? Infinity : 0, ease: "linear" }, scale: { duration: 0.8, repeat: running ? Infinity : 0 } }}>VS</motion.div></div>
          <motion.div className="lane plat" initial={{ opacity: 0, x: 40 }} animate={{ opacity: 1, x: 0 }} transition={{ type: "spring", stiffness: 120, damping: 18 }}>
            <div className="lane-head"><div className="icon"><Zap size={20} /></div><div><h2>PayGraph platform</h2><p>{result ? `${result.candidates_evaluated} candidate strategies evaluated in ${result.platform_runtime_ms.toFixed(1)} ms` : "Multi-objective search in progress…"}</p></div></div>
            <Steps steps={PLAT_STEPS} done={platDone} lane="plat" />
            <AnimatePresence>{revealed && (p ? (
              <motion.div initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} style={{ display: "grid", gap: 14 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}><Trophy size={16} color="var(--btc)" /><b>{p.name}</b><span className={`badge rail-${p.payment_rail}`}>{p.payment_rail}</span>{p.pareto_optimal && <span className="badge pareto">Pareto</span>}</div>
                <Settlement strategy={p} /><LaneMetrics s={p} />
              </motion.div>
            ) : <p className="message error">No feasible platform strategy in this scenario.</p>)}</AnimatePresence>
          </motion.div>
        </div>
      )}

      <div ref={resultsRef} />
      {/* No exit animation: a lingering (invisible) verdict would leave a large gap during a re-run. */}
      {revealed && d && t && p && (
          <motion.div key={`verdict-${runKey}`} className="stack" initial={{ opacity: 0 }} animate={{ opacity: 1 }}>
            <motion.h2 initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} style={{ fontSize: "1.6rem", marginTop: 10 }}>The <span className="gradient-text">verdict</span></motion.h2>
            <div className="verdict">
              <Delta label="Fee" icon={<Coins size={15} />} value={d.fee_saved_pct} unit="%" goodDirection="down" sub={d.fee_saved_sat !== null ? `${d.fee_saved_sat >= 0 ? "saved" : "extra"} ${fmt.sat(Math.abs(d.fee_saved_sat))}` : ""} delay={0.05} />
              <Delta label="Settlement time" icon={<Clock size={15} />} value={d.latency_reduction_pct} unit="%" goodDirection="down" sub={`${fmt.latency(t.estimated_latency)} → ${fmt.latency(p.estimated_latency)}`} delay={0.15} />
              <Delta label="Success probability" icon={<CheckCircle2 size={15} />} value={d.success_gain_pp} unit=" pp" goodDirection="up" sub={`${fmt.pct(t.success_probability)} → ${fmt.pct(p.success_probability)}`} delay={0.25} />
              <Delta label="Privacy risk" icon={<ShieldCheck size={15} />} value={d.privacy_risk_reduction_pp} unit=" pp" goodDirection="down" sub={`${fmt.pct(t.privacy_risk, 0)} → ${fmt.pct(p.privacy_risk, 0)} (heuristic)`} delay={0.35} />
            </div>
            <div className="grid-2">
              <Card className="chart-card" delay={0.2}>
                <div className="section-title"><h2>Objective profile</h2><span className="tag measured">Higher is better</span></div>
                <ResponsiveContainer width="100%" height={300}>
                  <RadarChart data={radarData(t, p)} outerRadius="72%">
                    <PolarGrid stroke="rgba(148,170,205,.18)" />
                    <PolarAngleAxis dataKey="axis" tick={{ fill: "#b4bfd1", fontSize: 12 }} />
                    <PolarRadiusAxis domain={[0, 100]} tick={false} axisLine={false} />
                    <Radar name="Traditional" dataKey="Traditional" stroke="#ff6b7f" fill="#ff6b7f" fillOpacity={0.18} animationDuration={1200} />
                    <Radar name="PayGraph" dataKey="PayGraph" stroke="#f7931a" fill="#f7931a" fillOpacity={0.35} animationDuration={1500} animationBegin={300} />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                  </RadarChart>
                </ResponsiveContainer>
              </Card>
              <Card delay={0.3}>
                <div className="section-title"><h2>Side-by-side</h2><span className="tag measured">Measured outputs</span></div>
                <div className="stack" style={{ gap: 16 }}>
                  {[
                    { l: "Fee (sat)", a: t.estimated_fee_sat, b: p.estimated_fee_sat, f: (v: number) => fmt.sat(v) },
                    { l: "Failure risk", a: t.failure_risk, b: p.failure_risk, f: (v: number) => fmt.pct(v) },
                    { l: "Privacy risk", a: t.privacy_risk, b: p.privacy_risk, f: (v: number) => fmt.pct(v, 0) },
                  ].map((row, i) => (
                    <div key={row.l}>
                      <div className="subtle" style={{ marginBottom: 6 }}>{row.l}</div>
                      <div className="hbar">
                        <HBar label="Traditional" value={row.a} max={Math.max(row.a, row.b)} display={row.f(row.a)} variant="trad" delay={i * 0.15} />
                        <HBar label="PayGraph" value={row.b} max={Math.max(row.a, row.b)} display={row.f(row.b)} delay={i * 0.15 + 0.1} />
                      </div>
                    </div>
                  ))}
                  <p className="subtle" style={{ margin: 0 }}>{p.explanation}</p>
                </div>
              </Card>
            </div>
            <Card delay={0.35} className="card-glow">
              <div className="section-title"><h2>AI verdict</h2><span className="tag prediction">Gemini · grounded in this run</span></div>
              <AiNarrator scenarioId={result?.scenario_summary.scenario_id} staticFee={runFee} label="Explain this result" prompt="Explain this head-to-head result to the audience: why the platform's recommendation beats (or loses to) the traditional wallet on each objective, and the key trade-off." />
            </Card>
          </motion.div>
      )}

      <Benchmark staticFee={staticFee} />
    </div>
  );
}

function Benchmark({ staticFee }: { staticFee: number }) {
  const [seeds, setSeeds] = useState("1,2,3");
  const [bench, setBench] = useState<BenchmarkResult>();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string>();
  async function run() {
    const parsed = parseSeeds(seeds);
    if (!parsed) { setError(SEEDS_ERROR); return; }
    setLoading(true); setError(undefined);
    try { setBench(await api.benchmark(parsed, staticFee)); }
    catch (cause) { setError(cause instanceof Error ? cause.message : "Benchmark failed"); }
    finally { setLoading(false); }
  }
  const s = bench?.summary;
  const byPreset = bench ? Object.keys(PRESETS).map((preset) => {
    const rows = bench.rows.filter((r) => r.preset === preset && r.traditional_fee_sat !== null && r.platform_fee_sat !== null);
    const avg = (f: (r: (typeof rows)[number]) => number) => rows.length ? rows.reduce((a, r) => a + f(r), 0) / rows.length : 0;
    return { preset: PRESETS[preset].replace(" · ", "\n"), Traditional: Math.round(avg((r) => r.traditional_fee_sat!)), PayGraph: Math.round(avg((r) => r.platform_fee_sat!)), tSuccess: Math.round(avg((r) => r.traditional_success!) * 100), pSuccess: Math.round(avg((r) => r.platform_success!) * 100) };
  }) : [];

  return (
    <Reveal>
      <section className="card card-glow" style={{ marginTop: 20 }}>
        <div className="section-title">
          <div><h2 style={{ fontSize: "1.4rem" }}>Benchmark across <span className="gradient-text">every market condition</span></h2><p className="muted" style={{ margin: "4px 0 0" }}>Fresh scenarios for all 8 presets × each seed. Both approaches run on the identical scenario.</p></div>
          <div className="toolbar"><label className="field" style={{ minWidth: 150 }}>Seeds<input value={seeds} onChange={(e) => setSeeds(e.target.value)} /></label><Button onClick={run} loading={loading}>{!loading && <BarChart3 size={16} />}Run benchmark</Button></div>
        </div>
        <StatusMessage error={error} />
        {!bench && !loading && <p className="subtle">Press <b>Run benchmark</b> to produce aggregate win rates. The results are measured on the simulator; nothing is pre-computed.</p>}
        {loading && <div className="grid-4">{Array.from({ length: 4 }).map((_, i) => <div key={i} className="shimmer" style={{ height: 150 }} />)}</div>}
        {bench && s && !loading && (
          <motion.div className="stack" initial={{ opacity: 0 }} animate={{ opacity: 1 }}>
            <div style={{ display: "flex", justifyContent: "space-around", flexWrap: "wrap", gap: 20, padding: "10px 0" }}>
              <WinRing value={s.overall_score_win_rate} label="Overall score" sub={`${s.scenarios} scenarios`} size={130} />
              <WinRing value={s.fee_win_rate ?? 0} label="Cheaper" color="#3ee89b" />
              <WinRing value={s.latency_win_rate ?? 0} label="Faster" color="#3de0ff" />
              <WinRing value={s.success_win_rate ?? 0} label="More reliable" color="#9b7bff" />
              <WinRing value={s.privacy_win_rate ?? 0} label="More private" color="#ffd84d" />
            </div>
            <div className="grid-2">
              <div>
                <h3 style={{ marginBottom: 10 }}>Average fee by preset (sat)</h3>
                <ResponsiveContainer width="100%" height={280}>
                  <BarChart data={byPreset} margin={{ left: -10 }}>
                    <CartesianGrid stroke="rgba(148,170,205,.1)" vertical={false} />
                    <XAxis dataKey="preset" tick={{ fill: "#7c889c", fontSize: 9 }} interval={0} angle={-20} textAnchor="end" height={60} />
                    <YAxis tick={{ fill: "#7c889c", fontSize: 11 }} />
                    <Tooltip cursor={{ fill: "rgba(247,147,26,.06)" }} />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Bar dataKey="Traditional" fill="#ff6b7f" radius={[6, 6, 0, 0]} animationDuration={1200} />
                    <Bar dataKey="PayGraph" fill="#f7931a" radius={[6, 6, 0, 0]} animationDuration={1400} animationBegin={200} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <div>
                <h3 style={{ marginBottom: 10 }}>Average success probability by preset (%)</h3>
                <ResponsiveContainer width="100%" height={280}>
                  <BarChart data={byPreset} margin={{ left: -10 }}>
                    <CartesianGrid stroke="rgba(148,170,205,.1)" vertical={false} />
                    <XAxis dataKey="preset" tick={{ fill: "#7c889c", fontSize: 9 }} interval={0} angle={-20} textAnchor="end" height={60} />
                    <YAxis domain={[0, 100]} tick={{ fill: "#7c889c", fontSize: 11 }} />
                    <Tooltip cursor={{ fill: "rgba(155,123,255,.06)" }} />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Bar name="Traditional" dataKey="tSuccess" fill="#ff6b7f" radius={[6, 6, 0, 0]} animationDuration={1200} />
                    <Bar name="PayGraph" dataKey="pSuccess" fill="#9b7bff" radius={[6, 6, 0, 0]} animationDuration={1400} animationBegin={200} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
            <div className="grid-4">
              {[
                { l: "Avg fee", a: fmt.sat(s.mean_traditional_fee_sat), b: fmt.sat(s.mean_platform_fee_sat) },
                { l: "Avg settlement", a: fmt.latency(s.mean_traditional_latency_ms), b: fmt.latency(s.mean_platform_latency_ms) },
                { l: "Avg success", a: fmt.pct(s.mean_traditional_success), b: fmt.pct(s.mean_platform_success) },
                { l: "Avg privacy risk", a: fmt.pct(s.mean_traditional_privacy_risk, 0), b: fmt.pct(s.mean_platform_privacy_risk, 0) },
              ].map((m, i) => (
                <motion.div key={m.l} className="metric" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.08 }}>
                  <dt>{m.l}</dt>
                  <dd style={{ fontSize: "1rem" }}><span style={{ color: "var(--trad)", textDecoration: "line-through", opacity: 0.8 }}>{m.a}</span> → <span className="gradient-text">{m.b}</span></dd>
                </motion.div>
              ))}
            </div>
            <p className="subtle" style={{ margin: 0 }}>A win rate below 100% is expected. Under a balanced profile the platform can accept slightly lower reliability or privacy in exchange for large cost and latency gains. The Pareto frontier makes that trade-off explicit.</p>
          </motion.div>
        )}
      </section>
    </Reveal>
  );
}
