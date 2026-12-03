"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { ArrowLeft, ArrowRight, Ban, Coins, Expand, Pause, Play, RotateCcw, ShieldCheck, Trophy, WalletCards, Zap } from "lucide-react";
import { algorithmName, api, bestRoute, fmt, PRESETS, rememberScenario, routePathKey } from "@/lib/api";
import type { BenchmarkResult, ComparisonResult, Recommendation, RouteCandidate, Scenario, UtxoSelection } from "@/types/api";
import { LightningGraphView } from "./lightning-graph";
import { StrategyCard } from "./payment-optimizer";
import { AiNarrator } from "./ai/narrator";
import { AnimatedNumber, Button, WinRing } from "./ui";
import { FeeHistogram } from "./viz/fee-histogram";
import { WalletCoins } from "./viz/wallet-coins";

type DemoData = { scenario: Scenario; utxo: UtxoSelection[]; reco: Recommendation; routes: RouteCandidate[]; compare: ComparisonResult; bench: BenchmarkResult };
const STATIC_FEE = 10;
const SLIDE_MS = 9000;

const slideAnim = { initial: { opacity: 0, x: 60, filter: "blur(8px)" }, animate: { opacity: 1, x: 0, filter: "blur(0px)" }, exit: { opacity: 0, x: -60, filter: "blur(8px)" }, transition: { duration: 0.5, ease: [0.22, 1, 0.36, 1] as const } };

function Head({ n, title, children }: { n: number; title: React.ReactNode; children: React.ReactNode }) {
  return (
    <div className="slide-head">
      <motion.div className="step-no" initial={{ opacity: 0 }} animate={{ opacity: 1 }}>STEP {String(n).padStart(2, "0")}</motion.div>
      <motion.h2 initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.08 }}>{title}</motion.h2>
      <motion.p initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.2 }}>{children}</motion.p>
    </div>
  );
}

function Pop({ children, delay = 0, className, style }: { children: React.ReactNode; delay?: number; className?: string; style?: React.CSSProperties }) {
  return <motion.div className={className} style={style} initial={{ opacity: 0, y: 20, scale: 0.97 }} animate={{ opacity: 1, y: 0, scale: 1 }} transition={{ delay, type: "spring", stiffness: 160, damping: 20 }}>{children}</motion.div>;
}

export function DemoPresentation() {
  const [preset, setPreset] = useState("high_congestion_high_liquidity");
  const [seed, setSeed] = useState(42);
  const [data, setData] = useState<DemoData>();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string>();
  const [slide, setSlide] = useState(0);
  const [autoplay, setAutoplay] = useState(false);
  const shellRef = useRef<HTMLDivElement>(null);

  const slides = data ? buildSlides(data) : [];
  const total = slides.length;
  const go = useCallback((delta: number) => setSlide((s) => Math.max(0, Math.min(total - 1, s + delta))), [total]);

  useEffect(() => {
    if (!data) return;
    const onKey = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement)?.tagName === "INPUT" || (e.target as HTMLElement)?.tagName === "SELECT") return;
      if (e.key === "ArrowRight" || e.key === " " || e.key === "PageDown") { e.preventDefault(); go(1); }
      if (e.key === "ArrowLeft" || e.key === "PageUp") { e.preventDefault(); go(-1); }
      if (e.key.toLowerCase() === "p") setAutoplay((a) => !a);
      if (e.key.toLowerCase() === "f") shellRef.current?.requestFullscreen?.().catch(() => undefined);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [data, go]);

  useEffect(() => {
    if (!autoplay || !data) return;
    if (slide >= total - 1) { setAutoplay(false); return; }
    const id = setTimeout(() => go(1), SLIDE_MS);
    return () => clearTimeout(id);
  }, [autoplay, slide, data, total, go]);

  async function start() {
    setLoading(true); setError(undefined);
    try {
      const scenario = await api.generateScenario({ preset, random_seed: seed });
      rememberScenario(scenario.scenario_id);
      const [utxo, reco, routes, compare, bench] = await Promise.all([
        api.compareUtxos(scenario),
        api.recommend(scenario.scenario_id, { amount_sat: scenario.payment_request.amount_sat, urgency: scenario.payment_request.urgency, target_confirmation_blocks: 3, preferred_mode: "auto", optimization_profile: "balanced" }),
        api.compareRoutes(scenario),
        api.compare(scenario.scenario_id, STATIC_FEE),
        api.benchmark([1, 2, 3], STATIC_FEE),
      ]);
      setData({ scenario, utxo: utxo.results, reco, routes: routes.routes, compare, bench });
      setSlide(0);
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to prepare the demo"); }
    finally { setLoading(false); }
  }

  if (!data) {
    return (
      <motion.div className="card card-glow" style={{ padding: 36, textAlign: "center", display: "grid", gap: 20, justifyItems: "center" }} initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }}>
        <motion.div animate={{ scale: [1, 1.08, 1], rotate: [0, 6, -6, 0] }} transition={{ duration: 3, repeat: Infinity }} style={{ width: 84, height: 84, borderRadius: 24, display: "grid", placeItems: "center", background: "var(--grad-btc)", color: "#1a0e00", boxShadow: "0 0 60px -6px rgba(247,147,26,.8)" }}><Play size={38} /></motion.div>
        <div><h2 style={{ fontSize: "1.8rem", marginBottom: 6 }}>Ready to present</h2><p className="muted" style={{ margin: 0, maxWidth: 560 }}>One click generates a simulated world and runs every algorithm live. You then step through nine slides. Use <span className="kbd">←</span> <span className="kbd">→</span> to navigate, <span className="kbd">P</span> for autoplay and <span className="kbd">F</span> for fullscreen.</p></div>
        <div className="toolbar" style={{ justifyContent: "center", width: "100%", maxWidth: 560 }}>
          <label className="field" style={{ flex: "2 1 220px" }}>Market condition<select value={preset} onChange={(e) => setPreset(e.target.value)}>{Object.entries(PRESETS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
          <label className="field" style={{ flex: "0 1 110px" }}>Seed<input type="number" value={seed} onChange={(e) => setSeed(Number(e.target.value))} /></label>
        </div>
        <Button className="lg" onClick={start} loading={loading}>{loading ? "Running simulator…" : <><Play size={18} />Start presentation</>}</Button>
        {error && <p className="message error">{error}</p>}
      </motion.div>
    );
  }

  return (
    <div className="demo-shell" ref={shellRef} style={{ background: "var(--bg)", padding: 4 }}>
      <div className="demo-progress">
        {slides.map((s, i) => (
          <button key={s.key} onClick={() => setSlide(i)} aria-label={`Go to ${s.key}`} title={s.key}>
            <motion.span className="fill" initial={false} animate={{ scaleX: i < slide ? 1 : i === slide ? (autoplay ? 1 : 1) : 0 }} transition={{ duration: i === slide && autoplay ? SLIDE_MS / 1000 : 0.3, ease: "linear" }} style={{ opacity: i === slide ? 1 : 0.7 }} />
          </button>
        ))}
      </div>
      <div className="demo-stage">
        <AnimatePresence mode="wait">
          <motion.div key={slides[slide].key} className="slide" {...slideAnim}>{slides[slide].node}</motion.div>
        </AnimatePresence>
      </div>
      <div className="card" style={{ padding: 14 }}>
        <AiNarrator compact key={slides[slide].key} scenarioId={data.scenario.scenario_id} staticFee={STATIC_FEE} label="AI narrate this slide" prompt={`Narrate slide ${slide + 1} of ${total} ("${slides[slide].key}") of the PayGraph demo.`} clientView={{ slide: slides[slide].key, slide_facts: slides[slide].facts }} />
      </div>
      <div className="demo-nav">
        <Button className="ghost" onClick={() => go(-1)} disabled={slide === 0}><ArrowLeft size={16} />Back</Button>
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
          <span className="subtle">{slide + 1} / {total}</span>
          <Button className="ghost sm" onClick={() => setAutoplay((a) => !a)}>{autoplay ? <Pause size={14} /> : <Play size={14} />}{autoplay ? "Pause" : "Autoplay"}</Button>
          <Button className="ghost sm" onClick={() => shellRef.current?.requestFullscreen?.().catch(() => undefined)}><Expand size={14} />Fullscreen</Button>
          <Button className="ghost sm" onClick={() => { setData(undefined); setAutoplay(false); }}><RotateCcw size={14} />Restart</Button>
        </div>
        <Button onClick={() => go(1)} disabled={slide === total - 1}>Next<ArrowRight size={16} /></Button>
      </div>
    </div>
  );
}

function buildSlides(d: DemoData): Array<{ key: string; node: React.ReactNode; facts?: Record<string, unknown> }> {
  const { scenario: s, utxo, reco, routes, compare: c, bench } = d;
  const m = s.mempool_state;
  const greedy = utxo.find((u) => u.algorithm.startsWith("greedy"));
  const bnb = utxo.find((u) => u.algorithm === "branch_and_bound" && u.feasible) ?? utxo.find((u) => u.feasible && !u.algorithm.startsWith("greedy"));
  const pickedSet = (u?: UtxoSelection) => new Set((u?.selected_utxos ?? []).map((x) => `${x.txid}:${x.output_index}`));
  const onchainPlatform = reco.all_strategies.find((x) => x.feasible && x.payment_rail === "onchain" && x.name.includes("balanced"));
  const winnerRoute = reco.recommended_strategy?.route ?? bestRoute(routes);
  const ranked = reco.all_strategies.filter((x) => x.feasible).sort((a, b) => (a.rank ?? 99) - (b.rank ?? 99)).slice(0, 4);
  const t = c.traditional; const p = c.platform; const sum = bench.summary;
  const balance = s.wallet_utxos.reduce((a, u) => a + u.value_sat, 0);
  const feeCutPct = sum.mean_traditional_fee_sat > 0 ? (1 - sum.mean_platform_fee_sat / sum.mean_traditional_fee_sat) * 100 : 0;
  const successGainPp = (sum.mean_platform_success - sum.mean_traditional_success) * 100;

  return [
    { key: "problem", facts: { topic: "traditional wallet rules: largest-first coins, hard-coded fee, on-chain only" }, node: (<>
      <Head n={1} title={<>Every Bitcoin payment is an <span className="gradient-text">optimization problem</span></>}>Which coins to spend, what fee to pay, and whether to use on-chain or Lightning. Traditional wallets answer all three with one fixed rule.</Head>
      <div className="grid-3">
        {[{ i: <Coins size={22} />, t: "Largest coins first", d: "Creates big change outputs and links your coin history together." }, { i: <Ban size={22} />, t: "Hard-coded fee", d: "Overpays when the mempool is calm and gets stuck when it's busy." }, { i: <WalletCards size={22} />, t: "On-chain only", d: "Waits ~10 minutes per block, even for a coffee-sized payment." }].map((x, i) => (
          <Pop key={x.t} delay={0.3 + i * 0.15} className="lane trad"><div className="lane-head"><div className="icon">{x.i}</div><h2>{x.t}</h2></div><p className="muted" style={{ margin: 0 }}>{x.d}</p></Pop>
        ))}
      </div>
    </>) },
    { key: "world", facts: { wallet_balance_sat: balance, utxos: s.wallet_utxos.length, congestion: m.congestion_level, fee_rates: [m.low_priority_fee_rate, m.medium_priority_fee_rate, m.high_priority_fee_rate], amount_sat: s.payment_request.amount_sat }, node: (<>
      <Head n={2} title={<>A reproducible <span className="gradient-text">simulated world</span></>}>Seed {s.random_seed} generates a wallet, a mempool and a Lightning network. Replaying the same seed produces the same world, so every comparison is fair.</Head>
      <div className="grid-3">
        <Pop delay={0.2} className="card"><h3 style={{ marginBottom: 12 }}>Wallet · <AnimatedNumber value={balance} format={(v) => fmt.sat(v)} /></h3><WalletCoins utxos={s.wallet_utxos} /></Pop>
        <Pop delay={0.35} className="card"><h3 style={{ marginBottom: 14 }}>Mempool · <span style={{ color: "var(--btc-2)" }}>{m.congestion_level} congestion</span></h3><FeeHistogram mempool={m} markers={[{ rate: m.medium_priority_fee_rate, label: `median ${m.medium_priority_fee_rate}`, color: "#ffd84d" }]} /></Pop>
        <Pop delay={0.5} className="card" style={{ display: "grid", gap: 10, alignContent: "start" }}>
          <h3>Payment request</h3>
          <div style={{ fontFamily: "var(--font-display)", fontSize: "2.4rem", fontWeight: 700 }} className="gradient-text"><AnimatedNumber value={s.payment_request.amount_sat} format={(v) => `${Math.round(v).toLocaleString()} sat`} /></div>
          <div className="kv"><span>Urgency <b>{s.payment_request.urgency}</b></span><span>Target <b>{s.payment_request.target_confirmation_blocks} blocks</b></span><span>LN nodes <b>{s.lightning_graph.nodes.length}</b></span><span>Channels <b>{s.lightning_graph.channels.length}</b></span></div>
        </Pop>
      </div>
    </>) },
    { key: "coins", facts: { greedy: greedy && { inputs: greedy.selected_utxos.length, fee: greedy.estimated_fee_sat, change: greedy.change_sat, privacy_risk: greedy.privacy_risk }, search: bnb && { algorithm: bnb.algorithm, inputs: bnb.selected_utxos.length, fee: bnb.estimated_fee_sat, change: bnb.change_sat, privacy_risk: bnb.privacy_risk } }, node: (<>
      <Head n={3} title={<>Coin selection: <span style={{ color: "var(--trad)" }}>greedy</span> vs <span className="gradient-text">search</span></>}>Highlighted coins are the ones each algorithm spends. Branch-and-Bound explores combinations to reduce the fee, the number of inputs and the leftover change.</Head>
      <div className="grid-2">
        {[{ u: greedy, cls: "trad", title: "Traditional · largest-first" }, { u: bnb, cls: "plat", title: `PayGraph · ${fmt.label(bnb?.algorithm ?? "")}` }].map(({ u, cls, title }, i) => (
          <Pop key={title} delay={0.2 + i * 0.25} className={`lane ${cls}`}>
            <h2 style={{ fontSize: "1.1rem" }}>{title}</h2>
            <WalletCoins utxos={s.wallet_utxos} picked={pickedSet(u)} max={30} />
            {u?.feasible && <div className="lane-metrics"><dl className="metric"><dt>Inputs</dt><dd>{u.selected_utxos.length}</dd></dl><dl className="metric"><dt>Fee</dt><dd><AnimatedNumber value={u.estimated_fee_sat} format={(v) => fmt.sat(v)} /></dd></dl><dl className="metric"><dt>Change</dt><dd><AnimatedNumber value={u.change_sat} format={(v) => fmt.sat(v)} /></dd></dl><dl className="metric"><dt>Privacy risk</dt><dd>{fmt.pct(u.privacy_risk, 0)}</dd></dl></div>}
          </Pop>
        ))}
      </div>
    </>) },
    { key: "fees", facts: { traditional_fee_rate: STATIC_FEE, traditional_success: t.success_probability, platform_onchain_fee_rate: onchainPlatform?.fee_rate_sat_vb, platform_onchain_success: onchainPlatform?.success_probability, congestion: m.congestion_level }, node: (<>
      <Head n={4} title={<>Fees that <span className="gradient-text">read the market</span></>}>The traditional wallet always pays {STATIC_FEE} sat/vB. PayGraph picks the lowest rate from the live fee distribution that still meets a 70% confirmation target.</Head>
      <Pop delay={0.2} className="card" style={{ paddingTop: 40 }}>
        <FeeHistogram mempool={m} bins={32} markers={[{ rate: STATIC_FEE, label: `Traditional fixed ${STATIC_FEE}`, color: "#ff6b7f" }, ...(onchainPlatform?.fee_rate_sat_vb ? [{ rate: onchainPlatform.fee_rate_sat_vb, label: `PayGraph dynamic ${onchainPlatform.fee_rate_sat_vb}`, color: "#f7931a" }] : [])]} />
      </Pop>
      <div className="grid-2">
        <Pop delay={0.4} className="delta"><div className="label">Traditional confirmation probability</div><div className="big" style={{ color: "var(--trad)" }}><AnimatedNumber value={t.success_probability * 100} format={(v) => `${v.toFixed(1)}%`} /></div><span>at a fixed {STATIC_FEE} sat/vB in a {m.congestion_level}-congestion mempool</span></Pop>
        {onchainPlatform && <Pop delay={0.55} className="delta good"><div className="label">PayGraph on-chain confirmation probability</div><div className="big"><AnimatedNumber value={onchainPlatform.success_probability * 100} format={(v) => `${v.toFixed(1)}%`} /></div><span>at {onchainPlatform.fee_rate_sat_vb} sat/vB, chosen from the market</span></Pop>}
      </div>
    </>) },
    { key: "lightning", facts: { routes: routes.slice(0, 6).map((r) => ({ algorithm: r.algorithm, feasible: r.feasible, hops: r.hop_count, fee: r.routing_fee_sat, success: r.predicted_success_probability })) }, node: (<>
      <Head n={5} title={<>Routing across <span style={{ color: "var(--bolt)" }}>Lightning</span></>}>Only channels with enough liquidity are searched. Dijkstra, BFS, K-shortest and min-cost flow each propose a path, and the ML model predicts which ones will succeed.</Head>
      <div className="routing-layout">
        <Pop delay={0.15}>{winnerRoute ? <LightningGraphView graph={s.lightning_graph} route={winnerRoute} height={430} /> : <p className="message error">No liquidity-feasible route in this world.</p>}</Pop>
        <div className="route-list">{routes.slice(0, 6).map((r, i) => (
          <Pop key={r.route_id} delay={0.3 + i * 0.08} className={`route-card ${r.route_id === winnerRoute?.route_id || (winnerRoute && routePathKey(r) === routePathKey(winnerRoute)) ? "selected" : ""}`}>
            <strong>{algorithmName(r.algorithm)}</strong><span>{r.feasible ? `${fmt.hops(r.hop_count)} · ${r.routing_fee_sat.toFixed(1)} sat · ${fmt.pct(r.predicted_success_probability)} success` : r.rejection_reason}</span>
          </Pop>))}</div>
      </div>
    </>) },
    { key: "ranking", facts: { candidates: reco.all_strategies.length, top: ranked.map((x) => ({ name: x.name, score: x.final_score, pareto: x.pareto_optimal })) }, node: (<>
      <Head n={6} title={<>Pareto frontier + <span className="gradient-text">weighted ranking</span></>}>{reco.all_strategies.length} candidate strategies are normalised across cost, latency, failure risk and privacy. Dominated options are marked, and the lowest weighted score wins.</Head>
      <div className="strategy-cards">{ranked.map((x, i) => <StrategyCard key={x.name} strategy={x} maxScore={Math.max(...ranked.map((r) => r.final_score ?? 0), 0.001)} index={i + 2} />)}</div>
      <Pop delay={0.6}><p className="subtle" style={{ margin: 0 }}>{reco.explanation}</p></Pop>
    </>) },
    { key: "showdown", facts: { deltas: c.deltas }, node: (<>
      <Head n={7} title={<>Head-to-head on the <span className="gradient-text">same payment</span></>}>The same scenario is sent to both approaches.</Head>
      <div className="vs-grid">
        <Pop delay={0.2} className="lane trad"><div className="lane-head"><div className="icon"><WalletCards size={20} /></div><div><h2>Traditional</h2><p>{t.payment_rail} · fixed {STATIC_FEE} sat/vB</p></div></div>
          {t.feasible && <div className="lane-metrics"><dl className="metric"><dt>Fee</dt><dd><AnimatedNumber value={t.estimated_fee_sat} format={(v) => fmt.sat(v)} /></dd></dl><dl className="metric"><dt>Settlement</dt><dd>{fmt.latency(t.estimated_latency)}</dd></dl><dl className="metric"><dt>Success</dt><dd>{fmt.pct(t.success_probability)}</dd></dl><dl className="metric"><dt>Privacy risk</dt><dd>{fmt.pct(t.privacy_risk, 0)}</dd></dl></div>}
        </Pop>
        <div className="vs-divider"><motion.div className="vs-badge" initial={{ scale: 0, rotate: -180 }} animate={{ scale: 1, rotate: 0 }} transition={{ delay: 0.4, type: "spring" }}>VS</motion.div></div>
        <Pop delay={0.5} className="lane plat"><div className="lane-head"><div className="icon"><Zap size={20} /></div><div><h2>PayGraph</h2><p>{p?.name}</p></div></div>
          {p && <div className="lane-metrics"><dl className="metric"><dt>Fee</dt><dd><AnimatedNumber value={p.estimated_fee_sat} format={(v) => fmt.sat(v)} /></dd></dl><dl className="metric"><dt>Settlement</dt><dd>{fmt.latency(p.estimated_latency)}</dd></dl><dl className="metric"><dt>Success</dt><dd>{fmt.pct(p.success_probability)}</dd></dl><dl className="metric"><dt>Privacy risk</dt><dd>{fmt.pct(p.privacy_risk, 0)}</dd></dl></div>}
        </Pop>
      </div>
      {c.deltas.fee_saved_pct !== null && (
        <div className="verdict">
          {[{ l: "Fee", v: c.deltas.fee_saved_pct, u: "%", up: false }, { l: "Settlement time", v: c.deltas.latency_reduction_pct, u: "%", up: false }, { l: "Success", v: c.deltas.success_gain_pp, u: " pp", up: true }, { l: "Privacy risk", v: c.deltas.privacy_risk_reduction_pp, u: " pp", up: false }].map((x, i) => {
            const good = (x.v ?? 0) >= 0; const arrow = good === x.up ? "↑" : "↓";
            return <Pop key={x.l} delay={0.8 + i * 0.12} className={`delta ${x.v === null ? "neutral" : good ? "good" : "bad"}`}><div className="label">{x.l}</div><div className="big">{x.v === null ? "—" : <AnimatedNumber value={Math.abs(x.v)} format={(v) => `${arrow} ${v.toFixed(1)}${x.u}`} />}</div></Pop>;
          })}
        </div>
      )}
    </>) },
    { key: "benchmark", facts: { summary: sum }, node: (<>
      <Head n={8} title={<>It holds up <span className="gradient-text">across market conditions</span></>}>{sum.scenarios} freshly generated scenarios (8 presets × 3 seeds). Both approaches are measured on each one.</Head>
      <Pop delay={0.2} className="card" style={{ display: "flex", justifyContent: "space-around", flexWrap: "wrap", gap: 24, padding: 30 }}>
        <WinRing value={sum.overall_score_win_rate} label="Overall score" size={150} />
        <WinRing value={sum.fee_win_rate ?? 0} label="Cheaper" color="#3ee89b" size={130} />
        <WinRing value={sum.latency_win_rate ?? 0} label="Faster" color="#3de0ff" size={130} />
        <WinRing value={sum.success_win_rate ?? 0} label="More reliable" color="#9b7bff" size={130} />
        <WinRing value={sum.privacy_win_rate ?? 0} label="More private" color="#ffd84d" size={130} />
      </Pop>
      <div className="grid-3">
        <Pop delay={0.5} className={`delta ${feeCutPct >= 0 ? "good" : "bad"}`}><div className="label">Average fee</div><div className="big"><AnimatedNumber value={Math.abs(feeCutPct)} format={(v) => `${feeCutPct >= 0 ? "↓" : "↑"} ${v.toFixed(0)}%`} /></div><span>{fmt.sat(sum.mean_traditional_fee_sat)} → {fmt.sat(sum.mean_platform_fee_sat)}</span></Pop>
        <Pop delay={0.62} className={`delta ${sum.mean_platform_latency_ms <= sum.mean_traditional_latency_ms ? "good" : "bad"}`}><div className="label">Average settlement</div><div className="big">{fmt.latency(sum.mean_platform_latency_ms)}</div><span>vs {fmt.latency(sum.mean_traditional_latency_ms)} on-chain</span></Pop>
        <Pop delay={0.74} className={`delta ${successGainPp >= 0 ? "good" : "bad"}`}><div className="label">Average success</div><div className="big"><AnimatedNumber value={Math.abs(successGainPp)} format={(v) => `${successGainPp >= 0 ? "↑" : "↓"} ${v.toFixed(1)} pp`} /></div><span>{fmt.pct(sum.mean_traditional_success)} → {fmt.pct(sum.mean_platform_success)}</span></Pop>
      </div>
    </>) },
    { key: "close", facts: { topic: "wrap-up: multi-objective, rail-agnostic, safe and reproducible" }, node: (<>
      <Head n={9} title={<>Better decisions, <span className="gradient-text">zero risk</span></>}>PayGraph is a research simulator. It never touches keys, never signs and never broadcasts, so every result can be reproduced from a seed.</Head>
      <div className="grid-3">
        {[{ i: <Trophy size={22} />, t: "Multi-objective", d: "Cost, latency, reliability and privacy are ranked together on a Pareto frontier." }, { i: <Zap size={22} />, t: "Rail-agnostic", d: "Compares on-chain and Lightning automatically for each payment." }, { i: <ShieldCheck size={22} />, t: "Safe & reproducible", d: "Synthetic data, seeded runs and exportable results." }].map((x, i) => (
          <Pop key={x.t} delay={0.25 + i * 0.15} className="lane plat"><div className="lane-head"><div className="icon">{x.i}</div><h2>{x.t}</h2></div><p className="muted" style={{ margin: 0 }}>{x.d}</p></Pop>
        ))}
      </div>
      <Pop delay={0.8}><p className="subtle" style={{ textAlign: "center" }}>Simulated research outputs · not financial advice · thank you!</p></Pop>
    </>) },
  ];
}
