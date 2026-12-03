"use client";
import { useCallback, useEffect, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { CheckCircle2, Copy, Droplets, ExternalLink, Radio, RefreshCw, Send, ShieldAlert, Split, Trophy, WalletCards } from "lucide-react";
import { api, fmt } from "@/lib/api";
import type { BroadcastResult, TestnetPlan, TestnetStatus, TxStatus, UtxoSelection } from "@/types/api";
import { StatusMessage } from "./page-header";
import { RecipientPicker } from "./recipient-picker";
import { AnimatedNumber, Button, Card, EmptyState, Segmented } from "./ui";
import { WalletCoins } from "./viz/wallet-coins";

const URGENCIES = ["low", "normal", "high", "urgent"] as const;
const NAMES: Record<string, string> = { "greedy:largest_first": "Greedy · largest-first (traditional)", branch_and_bound: "Branch-and-Bound", weighted_optimizer: "Weighted optimizer" };
const label = (a: string) => NAMES[a] ?? fmt.label(a.replace(":", " · "));
const short = (s: string, n = 10) => `${s.slice(0, n)}…${s.slice(-n)}`;
const errorText = (cause: unknown, fallback: string) => (cause instanceof Error ? cause.message : fallback);

export function TestnetWorkbench() {
  const [status, setStatus] = useState<TestnetStatus>();
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string>();
  const [recipient, setRecipient] = useState("");
  const [recipientLabel, setRecipientLabel] = useState<string>();
  const [refreshKey, setRefreshKey] = useState(0);
  const chooseRecipient = useCallback((address: string, name?: string) => { setRecipient(address); setRecipientLabel(name); }, []);
  const reportError = useCallback((message?: string) => setError(message), []);
  const [amount, setAmount] = useState(25_000);
  const [urgency, setUrgency] = useState<(typeof URGENCIES)[number]>("normal");
  const [target, setTarget] = useState(3);
  const [plan, setPlan] = useState<TestnetPlan>();
  const [planning, setPlanning] = useState(false);
  const [chosen, setChosen] = useState<UtxoSelection>();
  const [sending, setSending] = useState(false);
  const [splitting, setSplitting] = useState(false);
  const [sent, setSent] = useState<BroadcastResult>();
  const [history, setHistory] = useState<BroadcastResult[]>([]);

  const refresh = useCallback(async () => {
    setRefreshing(true);
    try {
      const [s, h] = await Promise.all([api.testnetStatus(), api.testnetHistory()]);
      setStatus(s); setHistory(h); setError(undefined); setRefreshKey((k) => k + 1);
    } catch (cause) { setError(errorText(cause, "Unable to reach the test network")); }
    finally { setRefreshing(false); }
  }, []);
  useEffect(() => { refresh(); }, [refresh]);
  // While waiting for faucet coins or a confirmation, poll so the balance appears on its own.
  const waiting = status?.configured && (status.confirmed_balance_sat === 0 || status.unconfirmed_balance_sat > 0);
  useEffect(() => {
    if (!waiting) return;
    const id = setInterval(refresh, 20_000);
    return () => clearInterval(id);
  }, [waiting, refresh]);

  async function runPlan() {
    setPlanning(true); setError(undefined); setChosen(undefined); setSent(undefined);
    try {
      const result = await api.testnetPlan({ recipient, amount_sat: amount, urgency, target_confirmation_blocks: target });
      setPlan(result);
      setChosen(result.results.find((r) => r.algorithm === result.recommended_algorithm));
    } catch (cause) { setError(errorText(cause, "Planning failed")); }
    finally { setPlanning(false); }
  }

  async function broadcast() {
    if (!plan || !chosen) return;
    setSending(true); setError(undefined);
    try {
      const result = await api.testnetSend({ recipient: plan.recipient, amount_sat: plan.amount_sat, fee_rate_sat_vb: plan.fee_rate_sat_vb, algorithm: chosen.algorithm, outpoints: chosen.selected_utxos.map((u) => `${u.txid}:${u.output_index}`) });
      setSent(result); setPlan(undefined); setChosen(undefined); refresh();
    } catch (cause) { setError(errorText(cause, "Broadcast failed")); }
    finally { setSending(false); }
  }

  async function split() {
    setSplitting(true); setError(undefined);
    try { setSent(await api.testnetSplit(8)); refresh(); }
    catch (cause) { setError(errorText(cause, "Split failed")); }
    finally { setSplitting(false); }
  }

  if (!status) return <div className="stack"><StatusMessage error={error}>{refreshing ? "Connecting to the test network…" : undefined}</StatusMessage></div>;
  if (!status.configured) return <EmptyState icon={<WalletCards size={40} />}><b>Testnet wallet not set up.</b><br />{status.setup_hint}</EmptyState>;

  const mempool = status.mempool_state;
  const confirmedCoins = status.utxos.filter((u) => u.spendable).length;
  return (
    <div className="stack">
      <div className="grid-2">
        <Card glow>
          <div className="section-title"><h2>Live wallet</h2><span className="tag measured"><Radio size={11} />{status.network.name}</span></div>
          <div className="subtle">Address</div>
          <div className="toolbar" style={{ marginTop: 4 }}>
            <code className="mono" style={{ fontSize: "0.82rem", wordBreak: "break-all", flex: 1 }}>{status.address}</code>
            <button className="btn ghost" type="button" title="Copy address" onClick={() => navigator.clipboard?.writeText(status.address ?? "")}><Copy size={14} /></button>
          </div>
          <div className="metric-grid" style={{ marginTop: 16 }}>
            <dl className="metric accent"><dt>Confirmed balance</dt><dd><AnimatedNumber value={status.confirmed_balance_sat} format={(v) => `${Math.round(v).toLocaleString()} sat`} /></dd><small>{confirmedCoins} spendable coins</small></dl>
            <dl className="metric"><dt>Pending</dt><dd>{fmt.sat(status.unconfirmed_balance_sat)}</dd><small>tip #{status.tip_height?.toLocaleString()}</small></dl>
          </div>
          {status.utxos.length > 0 ? <WalletCoins utxos={status.utxos} max={30} /> : <p className="message">The wallet is empty. Request coins from the faucet, wait for one block, then refresh.</p>}
          <div className="toolbar" style={{ marginTop: 14 }}>
            <a className="btn ghost" href={status.network.faucet_url} target="_blank" rel="noreferrer"><Droplets size={15} />Faucet</a>
            <a className="btn ghost" href={status.address_explorer_url} target="_blank" rel="noreferrer"><ExternalLink size={15} />Explorer</a>
            <Button className="ghost" onClick={refresh} loading={refreshing}>{!refreshing && <RefreshCw size={15} />}Refresh</Button>
            <Button className="ghost" onClick={split} loading={splitting} disabled={confirmedCoins === 0} title="Self-payment that splits the balance into 8 coins of different sizes, so the selectors have real choices"><Split size={15} />Split into 8 coins</Button>
          </div>
        </Card>

        <Card delay={0.1}>
          <div className="section-title"><h2>New payment</h2>{mempool && <span className="tag measured">Live mempool · {fmt.label(mempool.congestion_level)}</span>}</div>
          {mempool && <div className="kv" style={{ marginBottom: 16 }}>
            <span>Low <b>{mempool.low_priority_fee_rate} sat/vB</b></span><span>Medium <b>{mempool.medium_priority_fee_rate} sat/vB</b></span>
            <span>High <b>{mempool.high_priority_fee_rate} sat/vB</b></span><span>Backlog <b>{(mempool.backlog_vbytes / 1000).toFixed(1)} kvB</b></span>
          </div>}
          <div className="stack" style={{ gap: 12 }}>
            <RecipientPicker ownAddress={status.address ?? ""} value={recipient} onChange={chooseRecipient} onError={reportError} refreshKey={refreshKey} onBroadcast={(result) => { setSent(result); refresh(); }} />
            <label className="field">Amount (sat)
              <input type="number" min={546} step={1000} value={amount} onChange={(e) => setAmount(Number(e.target.value))} />
            </label>
            <div className="field">Urgency<Segmented id="tn-urgency" options={URGENCIES} value={urgency} onChange={setUrgency} /></div>
            <label className="field">Target confirmation (blocks)
              <input type="number" min={1} max={144} value={target} onChange={(e) => setTarget(Number(e.target.value))} />
            </label>
            {status.confirmed_balance_sat === 0 && <p className="message" style={{ margin: 0 }}>{status.unconfirmed_balance_sat > 0 ? `${fmt.sat(status.unconfirmed_balance_sat)} is waiting for its first confirmation (about ${status.network.block_interval_minutes < 1 ? `${status.network.block_interval_minutes * 60} seconds` : `${status.network.block_interval_minutes} minutes`}). Press Refresh after the next block.` : "No confirmed coins yet. Fund the wallet from the faucet (on-chain) before planning."}</p>}
            {status.confirmed_balance_sat > 0 && amount >= status.confirmed_balance_sat && <p className="message error" style={{ margin: 0 }}>The amount plus fee must be less than the confirmed balance ({fmt.sat(status.confirmed_balance_sat)}).</p>}
            <Button onClick={runPlan} loading={planning} disabled={!recipient || amount < 546 || status.confirmed_balance_sat === 0}>Plan with our algorithms</Button>
            <p className="subtle" style={{ margin: 0 }}>Planning only reads the chain. Nothing is signed until you approve a selection below.</p>
          </div>
        </Card>
      </div>

      <StatusMessage error={error} />

      {plan && (
        <>
          <Card>
            <div className="section-title"><h2>Fee decision</h2><span className="tag prediction">{plan.fee_rate_source}</span></div>
            <div className="kv" style={{ gridTemplateColumns: "repeat(4, minmax(0, 1fr))" }}>
              <span>Fee rate <b>{plan.fee_rate_sat_vb} sat/vB</b></span>
              <span>P(meet target) <b>{fmt.pct(plan.fee_estimate.probability_meeting_target, 0)}</b></span>
              <span>Expected blocks <b>{plan.fee_estimate.estimated_confirmation_blocks}</b></span>
              <span>≈ on this network <b>{plan.expected_latency_minutes_on_network} min</b></span>
            </div>
          </Card>
          <div className="grid-3">
            {plan.results.map((r, i) => {
              const picked = new Set(r.selected_utxos.map((u) => `${u.txid}:${u.output_index}`));
              const isChosen = chosen?.algorithm === r.algorithm;
              return (
                <motion.div key={r.algorithm} whileHover={r.feasible ? { y: -4 } : undefined} onClick={() => r.feasible && setChosen(r)} style={{ cursor: r.feasible ? "pointer" : "default" }}>
                  <Card delay={i * 0.1} className={isChosen ? "card-glow" : ""}>
                    <div className="section-title"><h3>{label(r.algorithm)}</h3>{r.algorithm === plan.recommended_algorithm && <span className="badge win"><Trophy size={10} /> suggested</span>}</div>
                    {r.feasible ? <>
                      <WalletCoins utxos={plan.wallet_utxos} picked={picked} max={30} />
                      <div className="kv" style={{ marginTop: 14 }}>
                        <span>Inputs <b>{r.selected_utxos.length}</b></span><span>Fee <b>{fmt.sat(r.estimated_fee_sat)}</b></span>
                        <span>Change <b>{fmt.sat(r.change_sat)}</b></span><span>Size <b>{r.estimated_vbytes} vB</b></span>
                        <span>Privacy risk <b>{fmt.pct(r.privacy_risk, 0)}</b></span><span>Runtime <b>{r.runtime_ms.toFixed(2)} ms</b></span>
                      </div>
                      <div className="subtle" style={{ marginTop: 10 }}>{isChosen ? "✓ Selected for review" : "Click to review this selection"}</div>
                    </> : <p className="message error">{r.termination_reason ?? "Infeasible"}</p>}
                  </Card>
                </motion.div>
              );
            })}
          </div>
          <p className="subtle" style={{ margin: 0 }}>{plan.recommendation_reason}</p>
        </>
      )}

      <AnimatePresence>
        {plan && chosen && (
          <motion.div key="review" initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 10 }}>
            <Card glow>
              <div className="section-title"><h2>Review &amp; approve</h2><span className="tag trad"><ShieldAlert size={11} />Real broadcast on {plan.network.key}</span></div>
              <div className="kv" style={{ gridTemplateColumns: "repeat(3, minmax(0, 1fr))" }}>
                <span>Algorithm <b>{label(chosen.algorithm)}</b></span><span>To <b>{recipientLabel && recipient === plan.recipient ? `${recipientLabel} · ` : ""}{short(plan.recipient, 6)}</b></span><span>Amount <b>{fmt.sat(plan.amount_sat)}</b></span>
                <span>Fee <b>{fmt.sat(chosen.estimated_fee_sat)}</b></span><span>Change back to you <b>{fmt.sat(chosen.change_sat)}</b></span><span>Fee rate <b>{plan.fee_rate_sat_vb} sat/vB</b></span>
              </div>
              <div className="subtle" style={{ marginTop: 12 }}>Coins spent: {chosen.selected_utxos.map((u) => `${short(u.txid, 6)}:${u.output_index} (${u.value_sat.toLocaleString()})`).join(" · ")}</div>
              <div className="toolbar" style={{ marginTop: 16 }}>
                <Button onClick={broadcast} loading={sending}>{!sending && <Send size={16} />}Sign &amp; broadcast</Button>
                <button type="button" className="btn ghost" onClick={() => setChosen(undefined)}>Cancel</button>
              </div>
            </Card>
          </motion.div>
        )}
      </AnimatePresence>

      {sent && <BroadcastTracker result={sent} blockMinutes={status.network.block_interval_minutes} onConfirmed={refresh} />}

      {history.length > 0 && (
        <Card>
          <div className="section-title"><h2>Broadcast history</h2><span className="tag measured">Real transactions</span></div>
          <div className="table-wrap"><table>
            <thead><tr><th>When</th><th>Algorithm</th><th>Amount</th><th>Fee</th><th>Model vs real size</th><th>Real fee rate</th><th>Tx</th></tr></thead>
            <tbody>{history.map((h) => (
              <tr key={h.txid}>
                <td>{new Date(h.broadcast_at).toLocaleString()}</td><td>{label(h.algorithm)}</td><td className="num">{fmt.sat(h.amount_sat)}</td><td className="num">{fmt.sat(h.fee_sat)}</td>
                <td className="num">{h.model_vbytes} → {h.actual_vsize} vB</td><td className="num">{h.actual_fee_rate_sat_vb} sat/vB</td>
                <td><a href={h.explorer_url} target="_blank" rel="noreferrer" className="mono">{short(h.txid, 6)}</a></td>
              </tr>
            ))}</tbody>
          </table></div>
        </Card>
      )}
    </div>
  );
}

function BroadcastTracker({ result, blockMinutes, onConfirmed }: { result: BroadcastResult; blockMinutes: number; onConfirmed: () => void }) {
  const [tx, setTx] = useState<TxStatus>();
  useEffect(() => {
    let stopped = false;
    const poll = async () => {
      try {
        const next = await api.testnetTx(result.txid);
        if (stopped) return;
        setTx(next);
        if (next.confirmed) { onConfirmed(); return; }
      } catch { /* explorer may not have indexed it yet */ }
      if (!stopped) timer = setTimeout(poll, 5000);
    };
    let timer = setTimeout(poll, 1500);
    return () => { stopped = true; clearTimeout(timer); };
  }, [result.txid, onConfirmed]);
  const steps = ["Signed by backend", "Accepted into mempool", tx?.confirmed ? `Confirmed in block #${tx.block_height?.toLocaleString()}` : `Waiting for a block (~${blockMinutes < 1 ? `${blockMinutes * 60}s` : `${blockMinutes} min`})`];
  const reached = tx?.confirmed ? 3 : 2;
  return (
    <Card glow>
      <div className="section-title"><h2>Transaction broadcast</h2><a className="btn ghost" href={result.explorer_url} target="_blank" rel="noreferrer"><ExternalLink size={15} />View on explorer</a></div>
      <div className="steps">
        {steps.map((text, i) => (
          <motion.div key={text} className={`step ${i < reached ? "done" : ""}`} initial={{ opacity: 0, x: -12 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: i * 0.15 }}>
            <span className="dot">{i < reached ? <CheckCircle2 size={14} /> : <motion.span animate={{ opacity: [0.3, 1, 0.3] }} transition={{ duration: 1.4, repeat: Infinity }}>●</motion.span>}</span>{text}
          </motion.div>
        ))}
      </div>
      <div className="kv" style={{ marginTop: 16, gridTemplateColumns: "repeat(3, minmax(0, 1fr))" }}>
        <span>txid <b>{short(result.txid, 8)}</b></span><span>Algorithm <b>{label(result.algorithm)}</b></span><span>Fee <b>{fmt.sat(result.fee_sat)}</b></span>
        <span>Model size <b>{result.model_vbytes} vB</b></span><span>Real signed size <b>{result.actual_vsize} vB</b></span><span>Real fee rate <b>{result.actual_fee_rate_sat_vb} sat/vB</b></span>
      </div>
      <p className="subtle" style={{ marginBottom: 0 }}>The size model the algorithms optimise ({result.model_vbytes} vB) compared with the real signed transaction ({result.actual_vsize} vB) is a measured validation of the simulator.</p>
    </Card>
  );
}
