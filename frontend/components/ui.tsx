"use client";
import { useEffect, useRef, useState } from "react";
import { animate, motion, useInView, useMotionValue, useTransform } from "motion/react";
import { Dices, Loader2 } from "lucide-react";
import { api, fmt, PRESETS, recallScenario, rememberScenario } from "@/lib/api";
import type { Scenario } from "@/types/api";

export const stagger = { hidden: {}, show: { transition: { staggerChildren: 0.07, delayChildren: 0.05 } } };
export const rise = { hidden: { opacity: 0, y: 18 }, show: { opacity: 1, y: 0, transition: { duration: 0.5, ease: [0.22, 1, 0.36, 1] as const } } };

export function AnimatedNumber({ value, format = (v) => Math.round(v).toLocaleString(), duration = 1.1 }: { value: number; format?: (v: number) => string; duration?: number }) {
  const ref = useRef<HTMLSpanElement>(null);
  const inView = useInView(ref, { once: true });
  const motionValue = useMotionValue(0);
  const text = useTransform(motionValue, (v) => format(v));
  useEffect(() => {
    if (!inView) return;
    const controls = animate(motionValue, value, { duration, ease: [0.16, 1, 0.3, 1] });
    return () => controls.stop();
  }, [inView, value, duration, motionValue]);
  return <motion.span ref={ref}>{text}</motion.span>;
}

export function Reveal({ children, delay = 0, className }: { children: React.ReactNode; delay?: number; className?: string }) {
  return (
    <motion.div className={className} initial={{ opacity: 0, y: 26 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true, margin: "-60px" }} transition={{ duration: 0.6, delay, ease: [0.22, 1, 0.36, 1] }}>
      {children}
    </motion.div>
  );
}

export function Card({ children, className = "", glow, delay = 0 }: { children: React.ReactNode; className?: string; glow?: boolean; delay?: number }) {
  return (
    <motion.section className={`card ${glow ? "card-glow" : ""} ${className}`} initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5, delay, ease: [0.22, 1, 0.36, 1] }}>
      {children}
    </motion.section>
  );
}

export function Button({ loading, children, className = "", ...props }: React.ButtonHTMLAttributes<HTMLButtonElement> & { loading?: boolean }) {
  return (
    <motion.button whileTap={{ scale: 0.97 }} className={`btn ${className}`} disabled={loading || props.disabled} {...(props as object)}>
      {loading ? <Loader2 size={16} className="spin-icon" style={{ animation: "spin .8s linear infinite" }} /> : null}
      {children}
    </motion.button>
  );
}

export function Segmented<T extends string>({ options, value, onChange, id }: { options: readonly T[]; value: T; onChange: (v: T) => void; id: string }) {
  return (
    <div className="segmented" role="radiogroup">
      {options.map((option) => (
        <button key={option} role="radio" aria-checked={value === option} className={value === option ? "on" : ""} onClick={() => onChange(option)} type="button">
          {value === option && <motion.span layoutId={`seg-${id}`} className="seg-pill" transition={{ type: "spring", stiffness: 500, damping: 36 }} />}
          <span>{fmt.label(option)}</span>
        </button>
      ))}
    </div>
  );
}

export function WinRing({ value, label, sub, size = 110, color = "var(--btc)" }: { value: number; label: string; sub?: string; size?: number; color?: string }) {
  const radius = size / 2 - 9;
  const circumference = 2 * Math.PI * radius;
  return (
    <div className="ring-wrap">
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`}>
        <circle cx={size / 2} cy={size / 2} r={radius} fill="none" stroke="rgba(148,170,205,.12)" strokeWidth="8" />
        <motion.circle cx={size / 2} cy={size / 2} r={radius} fill="none" stroke={color} strokeWidth="8" strokeLinecap="round" transform={`rotate(-90 ${size / 2} ${size / 2})`} strokeDasharray={circumference} initial={{ strokeDashoffset: circumference }} whileInView={{ strokeDashoffset: circumference * (1 - value) }} viewport={{ once: true }} transition={{ duration: 1.4, ease: [0.16, 1, 0.3, 1] }} style={{ filter: `drop-shadow(0 0 6px ${color})` }} />
        <text x="50%" y="50%" dominantBaseline="central" textAnchor="middle" fill="var(--ink)" style={{ fontFamily: "var(--font-display)", fontWeight: 700, fontSize: size * 0.22 }}>{Math.round(value * 100)}%</text>
      </svg>
      <span>{label}</span>
      {sub && <small>{sub}</small>}
    </div>
  );
}

export function HBar({ label, value, max, display, variant = "" , delay = 0 }: { label: string; value: number; max: number; display: string; variant?: "" | "trad" | "cool"; delay?: number }) {
  const pct = max > 0 ? Math.max(1.5, (value / max) * 100) : 0;
  return (
    <div className="hbar-row">
      <span className="muted">{label}</span>
      <div className="hbar-track"><motion.div className={`hbar-fill ${variant}`} initial={{ width: 0 }} whileInView={{ width: `${pct}%` }} viewport={{ once: true }} transition={{ duration: 1, delay, ease: [0.16, 1, 0.3, 1] }} /></div>
      <span className="num" style={{ textAlign: "right" }}>{display}</span>
    </div>
  );
}

export function EmptyState({ icon, children }: { icon: React.ReactNode; children: React.ReactNode }) {
  return (
    <motion.div className="empty" initial={{ opacity: 0, scale: 0.98 }} animate={{ opacity: 1, scale: 1 }}>
      <motion.div animate={{ y: [0, -6, 0] }} transition={{ duration: 3, repeat: Infinity, ease: "easeInOut" }}>{icon}</motion.div>
      <div>{children}</div>
    </motion.div>
  );
}

/** Shared scenario selector: pick a saved scenario or generate one instantly. */
export function ScenarioPicker({ onLoad, autoLoad = true, actionLabel, onAction, actionLoading }: { onLoad?: (scenario: Scenario) => void; autoLoad?: boolean; actionLabel?: string; onAction?: (scenario: Scenario) => void; actionLoading?: boolean }) {
  const [scenarios, setScenarios] = useState<Scenario[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState<string>();
  const [preset, setPreset] = useState("high_congestion_high_liquidity");

  useEffect(() => {
    api.scenarios().then((list) => {
      const recent = list.slice(0, 25);
      setScenarios(recent);
      const last = recallScenario();
      const initial = recent.find((s) => s.scenario_id === last) ?? recent[0];
      if (initial) { setSelectedId(initial.scenario_id); if (autoLoad) onLoad?.(initial); }
    }).catch((cause) => setError(cause instanceof Error ? cause.message : "Unable to load scenarios"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const current = scenarios.find((s) => s.scenario_id === selectedId);
  function choose(id: string) {
    setSelectedId(id); rememberScenario(id);
    const found = scenarios.find((s) => s.scenario_id === id);
    if (found) onLoad?.(found);
  }
  async function quickGenerate() {
    setGenerating(true); setError(undefined);
    try {
      const scenario = await api.generateScenario({ preset, random_seed: Math.floor(Math.random() * 10000) });
      setScenarios((list) => [scenario, ...list]);
      setSelectedId(scenario.scenario_id); rememberScenario(scenario.scenario_id); onLoad?.(scenario);
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to generate"); }
    finally { setGenerating(false); }
  }

  return (
    <div className="card" style={{ padding: 18 }}>
      <div className="toolbar">
        <label className="field" style={{ flex: "2 1 260px" }}>Scenario
          <select value={selectedId} onChange={(e) => choose(e.target.value)}>
            {scenarios.length === 0 && <option value="">No scenarios yet — generate one →</option>}
            {scenarios.map((s) => <option key={s.scenario_id} value={s.scenario_id}>{s.name} · {s.payment_request.amount_sat.toLocaleString()} sat</option>)}
          </select>
        </label>
        <label className="field" style={{ flex: "1 1 200px" }}>Quick preset
          <select value={preset} onChange={(e) => setPreset(e.target.value)}>
            {Object.entries(PRESETS).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </select>
        </label>
        <Button className="ghost" onClick={quickGenerate} loading={generating}>{!generating && <Dices size={16} />}New random</Button>
        {actionLabel && <Button onClick={() => current && onAction?.(current)} loading={actionLoading} disabled={!current}>{actionLabel}</Button>}
      </div>
      {error && <p className="message error" style={{ marginTop: 12, marginBottom: 0 }}>{error}</p>}
    </div>
  );
}
