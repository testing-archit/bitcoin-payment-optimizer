"use client";
import { useState } from "react";
import { motion } from "motion/react";
import { Network, Zap } from "lucide-react";
import { algorithmName, api, bestRoute, fmt, routePathKey } from "@/lib/api";
import type { RouteCandidate, Scenario } from "@/types/api";
import { LightningGraphView } from "./lightning-graph";
import { StatusMessage } from "./page-header";
import { Card, EmptyState, ScenarioPicker } from "./ui";

export function RoutingWorkbench() {
  const [scenario, setScenario] = useState<Scenario>();
  const [routes, setRoutes] = useState<RouteCandidate[]>([]);
  const [selected, setSelected] = useState<RouteCandidate>();
  const [error, setError] = useState<string>();
  const [loading, setLoading] = useState(false);

  async function run(source: Scenario) {
    setLoading(true); setError(undefined);
    try {
      const output = await api.compareRoutes(source);
      setScenario(source); setRoutes(output.routes); setSelected(bestRoute(output.routes));
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to compare routes"); }
    finally { setLoading(false); }
  }
  const best = bestRoute(routes);
  const tiedWithBest = best ? routes.filter((r) => r.feasible && r.route_id !== best.route_id && routePathKey(r) === routePathKey(best)).map((r) => algorithmName(r.algorithm)) : [];
  const g = scenario?.lightning_graph;
  const enabled = g?.channels.filter((c) => c.enabled && c.available_liquidity_sat >= (scenario?.payment_request.amount_sat ?? 0)).length ?? 0;

  return (
    <div className="stack">
      <ScenarioPicker actionLabel="Find routes" onAction={run} actionLoading={loading} autoLoad={false} />
      <StatusMessage error={error} />
      {!scenario && !error && <EmptyState icon={<Network size={40} />}>Find routes to draw the channel graph. The selected route is animated hop by hop, and channels without enough liquidity are never used.</EmptyState>}
      {scenario && g && (
        <div className="routing-layout">
          <Card className="graph-panel">
            <div className="section-title">
              <h2>Channel topology</h2>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}><span className="tag simulated">{g.nodes.length} nodes · {g.channels.length} channels</span><span className="tag measured">{enabled} channels can carry {fmt.sat(scenario.payment_request.amount_sat)}</span></div>
            </div>
            <LightningGraphView graph={g} route={selected} />
            {selected && <motion.p key={selected.route_id} className="subtle" initial={{ opacity: 0 }} animate={{ opacity: 1 }} style={{ marginBottom: 0 }}>Path: <span className="num">{selected.nodes.join(" → ")}</span></motion.p>}
          </Card>
          <Card className="route-list" delay={0.1}>
            <h2 style={{ marginBottom: 6 }}>Algorithm outputs</h2>
            {best && (
              <p className="subtle" style={{ margin: "0 0 4px" }}>
                Best route is picked by the lowest weighted score (fee, latency and failure risk).
                {tiedWithBest.length > 0 && <> {algorithmName(best.algorithm)} ties with {tiedWithBest.join(", ")}: they found the identical path.</>}
              </p>
            )}
            {routes.map((r, i) => (
              <motion.button key={r.route_id} className={`route-card ${selected?.route_id === r.route_id ? "selected" : ""}`} onClick={() => r.feasible && setSelected(r)} disabled={!r.feasible} initial={{ opacity: 0, x: 20 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: 0.15 + i * 0.06 }} whileHover={r.feasible ? { x: 4 } : undefined}>
                <strong style={{ display: "flex", alignItems: "center", gap: 6 }}>{selected?.route_id === r.route_id && <Zap size={13} color="var(--bolt)" />}{algorithmName(r.algorithm)}{best?.route_id === r.route_id && <span className="badge pareto" style={{ marginLeft: "auto" }}>Best</span>}</strong>
                {r.feasible ? (
                  <>
                    <span>{(r.parts?.length ?? 0) > 1 ? `${r.parts!.length} parts (${r.parts!.map((p) => fmt.sat(p.amount_sat)).join(" + ")}) · up to ` : ""}{fmt.hops(r.hop_count)} · {r.routing_fee_sat.toFixed(2)} sat fee · {fmt.latency(r.latency_ms)}</span>
                    <div className="score-bar" style={{ marginTop: 4 }}><motion.div initial={{ width: 0 }} animate={{ width: `${r.predicted_success_probability * 100}%` }} transition={{ duration: 0.8, delay: 0.3 + i * 0.06 }} style={{ background: "linear-gradient(90deg,#ffd84d,#f7931a)" }} /></div>
                    <span>{fmt.pct(r.predicted_success_probability)} predicted success · {r.runtime_ms.toFixed(2)} ms</span>
                  </>
                ) : <span>{r.rejection_reason}</span>}
              </motion.button>
            ))}
          </Card>
        </div>
      )}
    </div>
  );
}
