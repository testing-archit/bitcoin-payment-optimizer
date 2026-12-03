"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { motion } from "motion/react";
import { ArrowRight, BrainCircuit, Coins, Gauge, GitCompareArrows, Layers, MonitorPlay, Route, ShieldCheck, Sparkles, Swords, Trophy, WalletCards, Zap } from "lucide-react";
import { api, fmt } from "@/lib/api";
import type { BenchmarkResult } from "@/types/api";
import { AnimatedNumber, Reveal, rise, stagger } from "@/components/ui";

const orbitItems = [
  { icon: WalletCards, label: "UTXO search", radius: 44, duration: 22, offset: 0 },
  { icon: Gauge, label: "Fee market", radius: 44, duration: 22, offset: 120 },
  { icon: Zap, label: "Lightning", radius: 44, duration: 22, offset: 240 },
  { icon: BrainCircuit, label: "ML reliability", radius: 30, duration: 16, offset: 60 },
  { icon: Layers, label: "Pareto", radius: 30, duration: 16, offset: 240 },
];

function Orbit() {
  return (
    <motion.div className="orbit-stage" style={{ containerType: "inline-size" }} initial={{ opacity: 0, scale: 0.85 }} animate={{ opacity: 1, scale: 1 }} transition={{ duration: 0.9, ease: [0.22, 1, 0.36, 1] }} aria-hidden="true">
      {[88, 60].map((size) => <div key={size} className="orbit-ring" style={{ inset: `${(100 - size) / 2}%` }} />)}
      <motion.div className="orbit-core" animate={{ scale: [1, 1.04, 1] }} transition={{ duration: 4, repeat: Infinity, ease: "easeInOut" }}>
        <span style={{ fontFamily: "var(--font-display)", fontWeight: 800, fontSize: "3.4rem" }}>₿</span>
      </motion.div>
      {orbitItems.map(({ icon: Icon, label, radius, duration, offset }) => (
        <motion.div key={label} className="orbit-body" style={{ width: 0, height: 0 }} initial={{ rotate: offset }} animate={{ rotate: offset + 360 }} transition={{ duration, repeat: Infinity, ease: "linear" }}>
          <motion.div style={{ position: "absolute", left: `${radius}cqw`, top: 0 }} initial={{ rotate: -offset }} animate={{ rotate: -offset - 360 }} transition={{ duration, repeat: Infinity, ease: "linear" }}>
            <div className="orbit-chip"><Icon size={14} />{label}</div>
          </motion.div>
        </motion.div>
      ))}
      {Array.from({ length: 14 }).map((_, i) => (
        <motion.span key={i} style={{ position: "absolute", width: 4, height: 4, borderRadius: 4, background: i % 2 ? "var(--btc)" : "var(--cyan)", left: `${50 + 46 * Math.cos(i * 0.45)}%`, top: `${50 + 46 * Math.sin(i * 0.45)}%` }} animate={{ opacity: [0.1, 1, 0.1], scale: [0.6, 1.4, 0.6] }} transition={{ duration: 2.4, repeat: Infinity, delay: i * 0.18 }} />
      ))}
    </motion.div>
  );
}

const pipeline = [
  { icon: Coins, title: "Scenario", text: "Seeded wallet, mempool & channel graph" },
  { icon: WalletCards, title: "Coin selection", text: "Greedy · Branch-and-Bound · Weighted" },
  { icon: Route, title: "Route search", text: "BFS · Dijkstra · K-shortest · Min-cost flow" },
  { icon: BrainCircuit, title: "ML reliability", text: "Predicts route success probability" },
  { icon: Trophy, title: "Pareto ranking", text: "Normalise, filter dominated, score" },
];

function Pipeline() {
  return (
    <div className="pipeline">
      <svg className="pipe-svg" preserveAspectRatio="none" viewBox="0 0 1000 100" aria-hidden="true">
        <defs><linearGradient id="pipe" x1="0" x2="1"><stop offset="0" stopColor="#3de0ff" /><stop offset="1" stopColor="#f7931a" /></linearGradient></defs>
        <motion.path d="M 100 50 L 900 50" stroke="url(#pipe)" strokeWidth="2" fill="none" strokeDasharray="6 8" initial={{ pathLength: 0 }} whileInView={{ pathLength: 1 }} viewport={{ once: true }} transition={{ duration: 1.6 }} />
        {[0, 1, 2].map((i) => (
          <motion.circle key={i} r="5" cy="50" fill="#ffd84d" style={{ filter: "drop-shadow(0 0 6px #ffd84d)" }} initial={{ cx: 100, opacity: 0 }} animate={{ cx: [100, 900], opacity: [0, 1, 1, 0] }} transition={{ duration: 3.2, repeat: Infinity, delay: i * 1.07, ease: "easeInOut" }} />
        ))}
      </svg>
      {pipeline.map(({ icon: Icon, title, text }, i) => (
        <Reveal key={title} delay={i * 0.12}>
          <div className="card pipe-step">
            <div className="feature"><div className="icon" style={{ margin: "0 auto" }}><Icon size={20} /></div></div>
            <h3>{title}</h3><p>{text}</p>
          </div>
        </Reveal>
      ))}
    </div>
  );
}

export default function OverviewPage() {
  const [bench, setBench] = useState<BenchmarkResult>();
  useEffect(() => { api.benchmark([1, 2, 3], 10).then(setBench).catch(() => undefined); }, []);
  const s = bench?.summary;
  const feeSaved = s ? 1 - s.mean_platform_fee_sat / s.mean_traditional_fee_sat : 0;

  return (
    <div>
      <section className="hero">
        <motion.div variants={stagger} initial="hidden" animate="show">
          <motion.span variants={rise} className="eyebrow"><Sparkles size={12} />B.Tech CSE research project</motion.span>
          <motion.h1 variants={rise}>Stop paying Bitcoin <span className="gradient-text">the old way.</span></motion.h1>
          <motion.p variants={rise} className="lede">
            Traditional wallets pick the biggest coins, hard-code a fee and always go on-chain. PayGraph searches every on-chain and Lightning option, predicts reliability with ML and ranks them on a Pareto frontier. It runs entirely in simulation, so no real funds are involved.
          </motion.p>
          <motion.div variants={rise} className="hero-actions">
            <Link href="/demo" className="btn lg"><MonitorPlay size={18} />Start guided demo</Link>
            <Link href="/compare" className="btn ghost lg"><Swords size={18} />Traditional vs Ours</Link>
          </motion.div>
          <motion.div variants={rise} className="hero-stats">
            <div><strong className="gradient-text">{s ? <AnimatedNumber value={feeSaved * 100} format={(v) => `${v.toFixed(0)}%`} /> : "—"}</strong><span>lower average fees</span></div>
            <div><strong className="gradient-cool">{s ? <AnimatedNumber value={s.mean_traditional_latency_ms / Math.max(s.mean_platform_latency_ms, 1)} format={(v) => `${Math.round(v).toLocaleString()}×`} /> : "—"}</strong><span>faster settlement</span></div>
            <div><strong>{s ? <AnimatedNumber value={s.overall_score_win_rate * 100} format={(v) => `${v.toFixed(0)}%`} /> : "—"}</strong><span>scenarios won overall</span></div>
          </motion.div>
          {s && <motion.p className="subtle" initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 1 }} style={{ marginTop: 10 }}>Measured live just now on {s.scenarios} simulated scenarios (8 presets × 3 seeds) against a fixed 10 sat/vB largest-first wallet.</motion.p>}
        </motion.div>
        <Orbit />
      </section>

      <section className="section">
        <Reveal className="section-head"><h2>One payment, <span className="gradient-text">every option</span> considered</h2><p>Each request passes through five stages. Every number shown is labelled as a simulated input, model prediction or measured output.</p></Reveal>
        <Pipeline />
      </section>

      <section className="section">
        <Reveal className="section-head"><h2>Traditional wallet <span className="muted">vs</span> <span className="gradient-text">PayGraph</span></h2><p>How each approach decides on the same payment.</p></Reveal>
        <div className="grid-2">
          <Reveal>
            <div className="lane trad">
              <div className="lane-head"><div className="icon"><WalletCards size={20} /></div><div><h2>Traditional wallet</h2><p>One fixed rule for every payment</p></div></div>
              <div className="steps">
                {["Always on-chain, even for small payments", "Largest-first coin selection wastes UTXOs", "Hard-coded fee: overpays when calm, gets stuck when busy", "No reliability or privacy awareness"].map((t, i) => (
                  <motion.div key={t} className="step" initial={{ opacity: 0, x: -16 }} whileInView={{ opacity: 1, x: 0 }} viewport={{ once: true }} transition={{ delay: i * 0.1 }}><span className="dot">✕</span>{t}</motion.div>
                ))}
              </div>
            </div>
          </Reveal>
          <Reveal delay={0.15}>
            <div className="lane plat">
              <div className="lane-head"><div className="icon"><Zap size={20} /></div><div><h2>PayGraph platform</h2><p>Searches the options for each payment</p></div></div>
              <div className="steps">
                {["Compares on-chain and Lightning rails automatically", "Branch-and-Bound finds the cheapest valid coin set", "Fee rate is chosen from live mempool pressure", "ML reliability plus Pareto ranking across 4 objectives"].map((t, i) => (
                  <motion.div key={t} className="step done" initial={{ opacity: 0, x: 16 }} whileInView={{ opacity: 1, x: 0 }} viewport={{ once: true }} transition={{ delay: 0.15 + i * 0.1 }}><span className="dot">✓</span>{t}</motion.div>
                ))}
              </div>
            </div>
          </Reveal>
        </div>
        <Reveal delay={0.2}><div style={{ display: "flex", justifyContent: "center", marginTop: 26 }}><Link href="/compare" className="btn lg"><GitCompareArrows size={18} />Run the head-to-head <ArrowRight size={16} /></Link></div></Reveal>
      </section>

      <section className="section">
        <div className="grid-3">
          {[
            { icon: GitCompareArrows, t: "Reproducible by seed", d: "Every scenario records a seed, so the same wallet, mempool and graph can be replayed exactly." },
            { icon: Gauge, t: "Measured, not assumed", d: "Runtimes, costs and paths come from real algorithm runs and are kept separate from ML predictions." },
            { icon: ShieldCheck, t: "Safe by design", d: "No keys, no signing, no broadcasting. Only read-only provider interfaces are defined for live data." },
          ].map(({ icon: Icon, t, d }, i) => (
            <Reveal key={t} delay={i * 0.1}><motion.div className="card feature" whileHover={{ y: -6, borderColor: "rgba(247,147,26,.4)" }}><div className="icon"><Icon size={20} /></div><h3>{t}</h3><p>{d}</p></motion.div></Reveal>
          ))}
        </div>
        {s && <p className="subtle" style={{ textAlign: "center", marginTop: 30 }}>Average fee: traditional {fmt.sat(s.mean_traditional_fee_sat)} vs platform {fmt.sat(s.mean_platform_fee_sat)} · simulated research outputs, not financial advice.</p>}
      </section>
    </div>
  );
}
