"use client";
import { useCallback, useEffect, useState } from "react";
import { motion } from "motion/react";
import { ExternalLink, Plus, Trash2, Undo2 } from "lucide-react";
import { api, fmt } from "@/lib/api";
import type { BroadcastResult, RecipientInfo } from "@/types/api";
import { Button, Segmented } from "./ui";

const MODES = ["demo_recipient", "any_address", "my_wallet"] as const;
type Mode = (typeof MODES)[number];
const short = (s: string) => `${s.slice(0, 12)}…${s.slice(-8)}`;

/** Choose where a live payment goes: a generated demo wallet, any test address, or ourselves. */
export function RecipientPicker({ ownAddress, value, onChange, onBroadcast, onError, refreshKey }: {
  ownAddress: string; value: string; onChange: (address: string, label?: string) => void;
  onBroadcast: (result: BroadcastResult) => void; onError: (message?: string) => void; refreshKey: number;
}) {
  const [mode, setMode] = useState<Mode>("demo_recipient");
  const [recipients, setRecipients] = useState<RecipientInfo[]>([]);
  const [newLabel, setNewLabel] = useState("");
  const [creating, setCreating] = useState(false);
  const [busy, setBusy] = useState<string>();
  const [custom, setCustom] = useState("");

  const load = useCallback(async () => {
    try { setRecipients(await api.testnetRecipients()); }
    catch (cause) { onError(cause instanceof Error ? cause.message : "Unable to load recipients"); }
  }, [onError]);
  useEffect(() => { load(); }, [load, refreshKey]);
  useEffect(() => {
    if (mode === "demo_recipient" && !value && recipients[0]) onChange(recipients[0].address, recipients[0].label);
  }, [mode, value, recipients, onChange]);

  function switchMode(next: Mode) {
    setMode(next);
    if (next === "my_wallet") onChange(ownAddress, "My wallet");
    else if (next === "any_address") onChange(custom, "Custom address");
    else { const first = recipients[0]; onChange(first?.address ?? "", first?.label); }
  }

  async function create() {
    setCreating(true); onError(undefined);
    try {
      const made = await api.testnetCreateRecipient(newLabel);
      setRecipients((list) => [...list, made]); setNewLabel(""); onChange(made.address, made.label);
    } catch (cause) { onError(cause instanceof Error ? cause.message : "Unable to create recipient"); }
    finally { setCreating(false); }
  }

  async function sweep(r: RecipientInfo) {
    setBusy(r.address); onError(undefined);
    try { onBroadcast(await api.testnetSweepRecipient(r.address)); await load(); }
    catch (cause) { onError(cause instanceof Error ? cause.message : "Unable to return coins"); }
    finally { setBusy(undefined); }
  }

  async function remove(r: RecipientInfo) {
    setBusy(r.address); onError(undefined);
    try {
      await api.testnetDeleteRecipient(r.address);
      setRecipients((list) => list.filter((x) => x.address !== r.address));
      if (value === r.address) onChange("");
    } catch (cause) { onError(cause instanceof Error ? cause.message : "Unable to remove recipient"); }
    finally { setBusy(undefined); }
  }

  return (
    <div className="field">Send to
      <Segmented id="tn-recipient" options={MODES} value={mode} onChange={switchMode} />
        <motion.div key={mode} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.2 }} style={{ marginTop: 10 }}>
          {mode === "demo_recipient" && (
            <div className="stack" style={{ gap: 8 }}>
              {recipients.length === 0 && <p className="subtle" style={{ margin: 0 }}>No demo recipients yet. Generate one below. Its key stays on the backend, so you can send the coins back afterwards.</p>}
              {recipients.map((r) => {
                const selected = value === r.address;
                const funded = r.confirmed_balance_sat + r.unconfirmed_balance_sat > 0;
                return (
                  <motion.div key={r.address} layout onClick={() => onChange(r.address, r.label)} className="card" style={{ padding: "10px 12px", cursor: "pointer", borderColor: selected ? "var(--btc)" : undefined, boxShadow: selected ? "0 0 0 1px var(--btc)" : undefined }}>
                    <div role="radio" aria-checked={selected} aria-label={`Send to ${r.label}`} style={{ display: "grid", gridTemplateColumns: "14px minmax(0, 1fr) auto auto auto", alignItems: "center", gap: 10 }}>
                      <span style={{ width: 14, height: 14, borderRadius: 99, border: "2px solid var(--line-strong)", background: selected ? "var(--btc)" : "transparent", boxShadow: selected ? "0 0 8px var(--btc)" : undefined }} />
                      <div style={{ minWidth: 0 }}>
                        <b style={{ fontSize: "0.86rem" }}>{r.label}</b>
                        <div className="mono subtle" style={{ fontSize: "0.72rem", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{short(r.address)}</div>
                      </div>
                      <span className="num" style={{ fontSize: "0.78rem", whiteSpace: "nowrap" }}>{fmt.sat(r.confirmed_balance_sat)}{r.unconfirmed_balance_sat > 0 && <span className="subtle"> +{r.unconfirmed_balance_sat.toLocaleString()} pending</span>}</span>
                      <a className="btn ghost" style={{ padding: 6 }} href={r.explorer_url} target="_blank" rel="noreferrer" title="View on explorer" onClick={(e) => e.stopPropagation()}><ExternalLink size={13} /></a>
                      {funded
                        ? <Button className="ghost" style={{ padding: "6px 8px" }} title="Send this recipient's confirmed coins back to your wallet" disabled={r.confirmed_balance_sat === 0} loading={busy === r.address} onClick={(e) => { e.stopPropagation(); sweep(r); }}>{busy !== r.address && <Undo2 size={13} />}Return</Button>
                        : <Button className="ghost" style={{ padding: 6 }} title="Remove recipient" loading={busy === r.address} onClick={(e) => { e.stopPropagation(); remove(r); }}>{busy !== r.address && <Trash2 size={13} />}</Button>}
                    </div>
                  </motion.div>
                );
              })}
              <div className="toolbar" style={{ gap: 8 }}>
                <input value={newLabel} maxLength={40} onChange={(e) => setNewLabel(e.target.value)} placeholder="Label, e.g. Coffee shop" style={{ flex: 1 }} />
                <Button className="ghost" onClick={create} loading={creating}>{!creating && <Plus size={15} />}Generate recipient</Button>
              </div>
            </div>
          )}
          {mode === "any_address" && (
            <>
              <input value={custom} onChange={(e) => { setCustom(e.target.value.trim()); onChange(e.target.value.trim(), "Custom address"); }} placeholder="tb1q… (any test-network address)" spellCheck={false} style={{ width: "100%" }} />
              <p className="subtle" style={{ margin: "6px 0 0" }}>Any wallet on the same test network, such as a friend's wallet, another project or a faucet return address. Mainnet addresses are refused.</p>
            </>
          )}
          {mode === "my_wallet" && <p className="subtle" style={{ margin: 0 }}>Self-payment to <span className="mono">{short(ownAddress)}</span>. The coins stay with you and only the fee is spent.</p>}
        </motion.div>
    </div>
  );
}
