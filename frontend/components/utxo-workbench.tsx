"use client";
import { useState } from "react";
import { motion } from "motion/react";
import { Trophy, WalletCards } from "lucide-react";
import { api, fmt } from "@/lib/api";
import type { Scenario, UtxoSelection } from "@/types/api";
import { StatusMessage } from "./page-header";
import { Card, EmptyState, HBar, ScenarioPicker } from "./ui";
import { WalletCoins } from "./viz/wallet-coins";

const NAMES: Record<string, string> = { "greedy:largest_first": "Greedy · largest-first (traditional)", branch_and_bound: "Branch-and-Bound", weighted_optimizer: "Weighted optimizer", waste_aware: "Waste-aware (PayGraph v2)" };
const label = (a: string) => NAMES[a] ?? fmt.label(a.replace(":", " · "));

export function UtxoWorkbench() {
  const [scenario, setScenario] = useState<Scenario>();
  const [results, setResults] = useState<UtxoSelection[]>([]);
  const [error, setError] = useState<string>();
  const [loading, setLoading] = useState(false);

  async function run(source: Scenario) {
    setLoading(true); setError(undefined);
    try { setScenario(source); setResults((await api.compareUtxos(source)).results); }
    catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to compare UTXO algorithms"); }
    finally { setLoading(false); }
  }
  const feasible = results.filter((r) => r.feasible);
  const cheapest = feasible.reduce<UtxoSelection | undefined>((best, r) => (!best || r.estimated_fee_sat < best.estimated_fee_sat ? r : best), undefined);
  const maxOf = (f: (r: UtxoSelection) => number) => Math.max(...feasible.map(f), 1);

  return (
    <div className="stack">
      <ScenarioPicker actionLabel="Compare selectors" onAction={run} actionLoading={loading} autoLoad={false} />
      <StatusMessage error={error} />
      {results.length === 0 && !error && <EmptyState icon={<WalletCards size={40} />}>Pick a scenario and compare. Every selector sees the same wallet, payment amount and fee rate, and you can watch which coins each one spends.</EmptyState>}
      {results.length > 0 && scenario && (
        <>
          <div className="grid-3">
            {results.map((r, i) => {
              const picked = new Set(r.selected_utxos.map((u) => `${u.txid}:${u.output_index}`));
              const best = r === cheapest;
              return (
                <Card key={r.algorithm} delay={i * 0.12} className={best ? "card-glow" : ""}>
                  <div className="section-title"><h3>{label(r.algorithm)}</h3>{best && <span className="badge win"><Trophy size={10} /> cheapest</span>}</div>
                  {r.feasible ? (
                    <>
                      <WalletCoins utxos={scenario.wallet_utxos} picked={picked} max={30} />
                      <div className="kv" style={{ marginTop: 16 }}>
                        <span>Inputs <b>{r.selected_utxos.length}</b></span><span>Fee <b>{fmt.sat(r.estimated_fee_sat)}</b></span>
                        <span>Change <b>{fmt.sat(r.change_sat)}</b></span><span>Size <b>{r.estimated_vbytes} vB</b></span>
                        <span>Privacy risk <b>{fmt.pct(r.privacy_risk, 0)}</b></span><span>Runtime <b>{r.runtime_ms.toFixed(2)} ms</b></span>
                      </div>
                    </>
                  ) : <p className="message error">{r.termination_reason ?? "Infeasible"}</p>}
                </Card>
              );
            })}
          </div>
          <Card delay={0.3}>
            <div className="section-title"><h2>Head-to-head</h2><span className="tag measured">Measured output · {scenario.mempool_state.medium_priority_fee_rate} sat/vB</span></div>
            <div className="grid-2">
              {[
                { t: "Fee (sat)", f: (r: UtxoSelection) => r.estimated_fee_sat, d: (v: number) => fmt.sat(v) },
                { t: "Inputs spent", f: (r: UtxoSelection) => r.selected_utxos.length, d: (v: number) => String(v) },
                { t: "Change output (sat)", f: (r: UtxoSelection) => r.change_sat, d: (v: number) => fmt.sat(v) },
                { t: "Search nodes explored", f: (r: UtxoSelection) => r.nodes_explored, d: (v: number) => v.toLocaleString() },
                { t: "Waste vs spending later (sat)", f: (r: UtxoSelection) => Math.max(0, r.waste_sat ?? 0), d: (v: number) => fmt.sat(v) },
              ].map((metric, mi) => (
                <div key={metric.t}>
                  <div className="subtle" style={{ marginBottom: 8 }}>{metric.t}</div>
                  <div className="hbar">{feasible.map((r, i) => <HBar key={r.algorithm} label={label(r.algorithm).split(" ·")[0].split(" (")[0]} value={metric.f(r)} max={maxOf(metric.f)} display={metric.d(metric.f(r))} variant={r.algorithm.startsWith("greedy") ? "trad" : i % 2 ? "cool" : ""} delay={mi * 0.1 + i * 0.08} />)}</div>
                </div>
              ))}
            </div>
            <motion.p className="subtle" initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 1 }} style={{ marginTop: 16, marginBottom: 0 }}>
              Largest-first is what most traditional wallets do. It finishes fast, but it often leaves a large change output and links coin clusters together. Branch-and-Bound searches for combinations that remove change entirely. The waste-aware selector also weighs Bitcoin Core’s waste metric: when fees are low it spends extra small coins now (consolidating), and it prefers transactions without change, which chain analysis cannot link back to you.
            </motion.p>
          </Card>
        </>
      )}
    </div>
  );
}
