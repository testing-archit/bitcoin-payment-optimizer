"use client";
import { motion } from "motion/react";
import type { MempoolState } from "@/types/api";

export function FeeHistogram({ mempool, bins = 24, markers = [] }: { mempool: MempoolState; bins?: number; markers?: Array<{ rate: number; label: string; color: string }> }) {
  const values = mempool.fee_rate_distribution.length ? mempool.fee_rate_distribution : [mempool.low_priority_fee_rate, mempool.medium_priority_fee_rate, mempool.high_priority_fee_rate];
  const max = Math.max(...values, ...markers.map((m) => m.rate)) * 1.02;
  const counts = Array.from({ length: bins }, () => 0);
  values.forEach((v) => { counts[Math.min(bins - 1, Math.floor((v / max) * bins))] += 1; });
  const peak = Math.max(...counts, 1);
  return (
    <div style={{ position: "relative" }}>
      <div className="fee-hist">
        {counts.map((c, i) => <motion.div key={i} initial={{ height: 0 }} animate={{ height: `${(c / peak) * 100}%` }} transition={{ delay: i * 0.025, type: "spring", stiffness: 120, damping: 16 }} />)}
      </div>
      {markers.map((m, i) => (
        <motion.div key={m.label} initial={{ opacity: 0, y: -10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.6 + i * 0.15 }} style={{ position: "absolute", top: -4, bottom: 18, left: `${(m.rate / max) * 100}%`, borderLeft: `2px dashed ${m.color}` }}>
          <span style={{ position: "absolute", top: -2 + i * 16, left: 4, fontSize: 10, color: m.color, whiteSpace: "nowrap", fontFamily: "var(--font-mono)" }}>{m.label}</span>
        </motion.div>
      ))}
      <div className="gauge-label"><span>0 sat/vB</span><span>{max.toFixed(0)} sat/vB</span></div>
    </div>
  );
}
