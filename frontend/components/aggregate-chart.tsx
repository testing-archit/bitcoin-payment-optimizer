"use client";
import { useMemo, useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, ErrorBar, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { fmt } from "@/lib/api";

type Aggregates = Record<string, Record<string, Record<string, number>>>;
const COLORS = ["#f7931a", "#3de0ff", "#9b7bff", "#3ee89b", "#ffd84d", "#ff6b7f", "#66a3ff"];

export function AggregateChart({ aggregates, height = 300 }: { aggregates: Aggregates; height?: number }) {
  const metrics = useMemo(() => Array.from(new Set(Object.values(aggregates).flatMap((m) => Object.keys(m)))).filter((m) => m !== "feasible"), [aggregates]);
  const [chosen, setChosen] = useState<string>();
  // Fall back to a default when the chosen metric does not exist in a newly loaded experiment.
  const metric = chosen && metrics.includes(chosen) ? chosen : metrics.find((m) => /fee|cost/.test(m)) ?? metrics[0];
  const data = Object.entries(aggregates).map(([algorithm, m], i) => ({ algorithm: fmt.label(algorithm), mean: m[metric]?.mean ?? 0, ci: m[metric]?.confidence_interval_95 ?? 0, fill: COLORS[i % COLORS.length] }));
  return (
    <div>
      <label className="field" style={{ maxWidth: 320, marginBottom: 12 }}>Metric<select value={metric} onChange={(e) => setChosen(e.target.value)}>{metrics.map((m) => <option key={m} value={m}>{fmt.label(m)}</option>)}</select></label>
      <ResponsiveContainer width="100%" height={height}>
        <BarChart data={data} key={metric}>
          <CartesianGrid stroke="rgba(148,170,205,.1)" vertical={false} />
          <XAxis dataKey="algorithm" tick={{ fill: "#b4bfd1", fontSize: 10 }} interval={0} angle={-12} textAnchor="end" height={54} />
          <YAxis tick={{ fill: "#7c889c", fontSize: 11 }} />
          <Tooltip cursor={{ fill: "rgba(247,147,26,.05)" }} formatter={(v: number) => v.toFixed(4)} />
          <Bar dataKey="mean" radius={[7, 7, 0, 0]} animationDuration={1000}>
            {data.map((d) => <Cell key={d.algorithm} fill={d.fill} />)}
            <ErrorBar dataKey="ci" width={6} stroke="#eef2f8" strokeOpacity={0.6} />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
      <p className="subtle" style={{ margin: 0 }}>Bars show the mean. Whiskers show the 95% confidence interval (t-distribution) across seeds.</p>
    </div>
  );
}
