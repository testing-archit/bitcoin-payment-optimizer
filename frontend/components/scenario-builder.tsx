"use client";
import { useState } from "react";
import { motion } from "motion/react";
import { Coins, Dices, FlaskConical, Gauge, Network, Wallet } from "lucide-react";
import { api, fmt, PRESETS, rememberScenario } from "@/lib/api";
import type { Scenario } from "@/types/api";
import { Metric } from "./metric";
import { StatusMessage } from "./page-header";
import { Button, Card, EmptyState, stagger } from "./ui";
import { FeeHistogram } from "./viz/fee-histogram";
import { WalletCoins } from "./viz/wallet-coins";

export function ScenarioBuilder() {
  const [seed, setSeed] = useState(42); const [preset, setPreset] = useState("low_congestion_high_liquidity"); const [amount, setAmount] = useState(250000); const [utxos, setUtxos] = useState(12); const [nodes, setNodes] = useState(20); const [degree, setDegree] = useState(4); const [liquidity, setLiquidity] = useState("high");
  const [scenario, setScenario] = useState<Scenario>(); const [error, setError] = useState<string>(); const [loading, setLoading] = useState(false);

  async function generate() {
    setLoading(true); setError(undefined);
    try {
      const generated = await api.generateScenario({ preset, random_seed: seed, payment_amount_sat: amount, number_of_utxos: utxos, lightning_node_count: nodes, average_degree: degree, liquidity_level: liquidity });
      setScenario(generated); rememberScenario(generated.scenario_id);
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to generate the scenario"); }
    finally { setLoading(false); }
  }
  const balance = scenario?.wallet_utxos.reduce((sum, item) => sum + item.value_sat, 0) ?? 0;
  const m = scenario?.mempool_state;

  return (
    <div className="split">
      <Card className="stack" glow>
        <div><h2>Controlled inputs</h2><p className="muted" style={{ margin: 0 }}>Every generator uses the supplied random seed.</p></div>
        <label className="field">Scenario preset<select value={preset} onChange={(e) => setPreset(e.target.value)}>{Object.entries(PRESETS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        <label className="field">Random seed
          <div style={{ display: "flex", gap: 8 }}><input type="number" value={seed} onChange={(e) => setSeed(Number(e.target.value))} /><Button type="button" className="ghost sm" onClick={() => setSeed(Math.floor(Math.random() * 10000))} aria-label="Random seed"><Dices size={15} /></Button></div>
        </label>
        <label className="field">Payment <span className="hint">{amount.toLocaleString()} sat</span><input type="range" min={1000} max={2000000} step={1000} value={amount} onChange={(e) => setAmount(Number(e.target.value))} /></label>
        <div className="grid-2" style={{ gap: 12 }}>
          <label className="field">Wallet UTXOs<input type="number" min="0" value={utxos} onChange={(e) => setUtxos(Number(e.target.value))} /></label>
          <label className="field">Lightning nodes<input type="number" min="2" value={nodes} onChange={(e) => setNodes(Number(e.target.value))} /></label>
          <label className="field">Average degree<input type="number" min="1" max="20" value={degree} onChange={(e) => setDegree(Number(e.target.value))} /></label>
          <label className="field">Liquidity<select value={liquidity} onChange={(e) => setLiquidity(e.target.value)}><option value="low">Low</option><option value="medium">Medium</option><option value="high">High</option></select></label>
        </div>
        <Button onClick={generate} loading={loading}>{!loading && <FlaskConical size={16} />}Generate scenario</Button>
        <StatusMessage error={error} />
      </Card>
      <Card delay={0.1} className="stack">
        <div className="section-title" style={{ marginBottom: 0 }}><h2>Generated world</h2><span className="tag simulated">Simulated input assumptions</span></div>
        {!scenario && <EmptyState icon={<Wallet size={40} />}>Generate a scenario to see its wallet, fee market and Lightning topology.</EmptyState>}
        {scenario && m && (
          <motion.div key={scenario.scenario_id} className="stack" initial="hidden" animate="show" variants={stagger}>
            <p className="scenario-id">{scenario.name} · {scenario.scenario_id}</p>
            <motion.div className="metric-grid" variants={stagger}>
              <Metric icon={<Coins size={12} />} label="Wallet balance" numeric={balance} format={(v) => fmt.sat(v)} accent />
              <Metric icon={<Gauge size={12} />} label="Mempool" value={m.congestion_level} note={`${(m.backlog_vbytes / 1e6).toFixed(1)} MvB backlog`} />
              <Metric icon={<Network size={12} />} label="Channels" numeric={scenario.lightning_graph.channels.length} />
              <Metric label="Payment" numeric={scenario.payment_request.amount_sat} format={(v) => fmt.sat(v)} note={scenario.payment_request.urgency} />
            </motion.div>
            <div className="grid-2">
              <div><h3 style={{ marginBottom: 12 }}>Wallet UTXOs <span className="muted" style={{ fontWeight: 400 }}>· {scenario.wallet_utxos.length} coins, size ∝ value</span></h3><WalletCoins utxos={scenario.wallet_utxos} /></div>
              <div><h3 style={{ marginBottom: 14 }}>Fee-rate market</h3><FeeHistogram mempool={m} markers={[{ rate: m.low_priority_fee_rate, label: "low", color: "#3ee89b" }, { rate: m.medium_priority_fee_rate, label: "medium", color: "#ffd84d" }, { rate: m.high_priority_fee_rate, label: "high", color: "#ff6b7f" }]} /></div>
            </div>
            <div className="table-wrap"><table><thead><tr><th>UTXO</th><th>Value</th><th>Confirmations</th><th>Script</th><th>Cluster</th><th>Privacy</th></tr></thead>
              <tbody>{scenario.wallet_utxos.slice(0, 8).map((u, i) => (
                <motion.tr key={u.txid + u.output_index} initial={{ opacity: 0, x: -10 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: 0.3 + i * 0.04 }}>
                  <td className="num">{u.txid.slice(0, 10)}…:{u.output_index}</td><td className="num">{u.value_sat.toLocaleString()}</td><td>{u.confirmations}</td><td>{u.script_type}</td><td>{u.cluster_id}</td><td>{fmt.pct(u.privacy_score, 0)}</td>
                </motion.tr>))}</tbody></table></div>
          </motion.div>
        )}
      </Card>
    </div>
  );
}
