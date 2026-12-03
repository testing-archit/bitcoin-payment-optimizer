"use client";
import { useEffect, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { BrainCircuit, Check, Cpu, Loader2 } from "lucide-react";
import { api, fmt } from "@/lib/api";
import type { ModelReport } from "@/types/api";
import { StatusMessage } from "./page-header";
import { Button, Card, EmptyState, HBar } from "./ui";

const TRAIN_STEPS = ["Simulate labelled route attempts", "Split train / validation / test", "Fit Logistic Regression", "Fit Random Forest", "Fit Gradient Boosting", "Cross-validate & calibrate", "Select on validation metrics"];

type Importance = { feature: string; importance: number };
type CalPoint = { mean_predicted_probability: number; observed_success_rate: number };
const num = (v: unknown) => (typeof v === "number" ? v : undefined);
const metric = (v: unknown) => (typeof v === "number" ? v.toFixed(3) : v == null ? "—" : String(v));

export function MlWorkbench() {
  const [size, setSize] = useState(2000); const [seed, setSeed] = useState(42);
  const [models, setModels] = useState<ModelReport[]>([]); const [selectedModelId, setSelectedModelId] = useState<string>(); const [focusId, setFocusId] = useState<string>();
  const [message, setMessage] = useState<string>(); const [error, setError] = useState<string>();
  const [training, setTraining] = useState(false); const [step, setStep] = useState(0);

  useEffect(() => { api.models().then((m) => { setModels(m); setFocusId(m[0]?.model_id); }).catch(() => undefined); }, []);
  useEffect(() => {
    if (!training) return;
    setStep(0);
    const id = setInterval(() => setStep((s) => Math.min(s + 1, TRAIN_STEPS.length - 1)), 550);
    return () => clearInterval(id);
  }, [training]);

  async function train() {
    setError(undefined); setMessage(undefined); setTraining(true);
    try {
      const dataset = await api.generateDataset(size, seed);
      const result = await api.trainModels(size, seed);
      setModels(result.models); setSelectedModelId(result.selected_model_id); setFocusId(result.selected_model_id ?? result.models[0]?.model_id);
      setMessage(`Created ${dataset.rows.toLocaleString()} synthetic route labels (success rate ${Math.round(dataset.success_rate * 100)}%). ${result.selection_reason}`);
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to train models"); }
    finally { setStep(TRAIN_STEPS.length); setTimeout(() => setTraining(false), 400); }
  }

  const focus = models.find((m) => m.model_id === focusId) ?? models[0];
  const importance = (focus?.metrics.feature_importance as Importance[] | undefined) ?? [];
  const calibration = ((focus?.metrics.calibration_curve as CalPoint[] | undefined) ?? []).map((p) => ({ predicted: +(p.mean_predicted_probability * 100).toFixed(1), observed: +(p.observed_success_rate * 100).toFixed(1), ideal: +(p.mean_predicted_probability * 100).toFixed(1) }));
  const confusion = focus?.metrics.confusion_matrix as number[][] | undefined;
  const comparison = models.map((m) => ({ name: m.model_name.replace("Classifier", ""), "ROC-AUC": num(m.metrics.roc_auc), F1: num(m.metrics.f1), Accuracy: num(m.metrics.accuracy), "1 − Brier": num(m.metrics.brier_score) !== undefined ? +(1 - (m.metrics.brier_score as number)).toFixed(4) : undefined }));

  return (
    <div className="stack">
      <Card>
        <div className="toolbar">
          <label className="field">Synthetic route attempts <span className="hint">{size.toLocaleString()}</span><input type="range" min={200} max={20000} step={100} value={size} onChange={(e) => setSize(Number(e.target.value))} /></label>
          <label className="field" style={{ flex: "0 1 140px" }}>Random seed<input type="number" value={seed} onChange={(e) => setSeed(Number(e.target.value))} /></label>
          <Button onClick={train} loading={training}>{!training && <Cpu size={16} />}Generate &amp; train</Button>
        </div>
      </Card>
      <AnimatePresence>
        {training && (
          <motion.div className="card" initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }}>
            <div className="steps" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))" }}>
              {TRAIN_STEPS.map((s, i) => (
                <motion.div key={s} className={`step ${i < step ? "done" : i === step ? "active" : ""}`} initial={{ opacity: 0, y: 8 }} animate={{ opacity: i <= step ? 1 : 0.4, y: 0 }} transition={{ delay: i * 0.04 }}>
                  <span className="dot" style={i < step ? { background: "var(--grad-cool)", color: "#04121a", borderColor: "transparent" } : undefined}>{i < step ? <Check size={12} /> : i === step ? <Loader2 size={12} style={{ animation: "spin .8s linear infinite" }} /> : i + 1}</span>{s}
                </motion.div>
              ))}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
      <StatusMessage error={error}>{message}</StatusMessage>
      {models.length === 0 && !error && !training && <EmptyState icon={<BrainCircuit size={40} />}>No model has been trained yet. Until one is, predictions use the deterministic simulated channel model.</EmptyState>}
      {models.length > 0 && (
        <>
          <Card delay={0.05}>
            <div className="section-title"><h2>Held-out model comparison</h2><span className="tag prediction">Synthetic ML evaluation</span></div>
            <ResponsiveContainer width="100%" height={280}>
              <BarChart data={comparison}>
                <CartesianGrid stroke="rgba(148,170,205,.1)" vertical={false} />
                <XAxis dataKey="name" tick={{ fill: "#b4bfd1", fontSize: 11 }} />
                <YAxis domain={[0, 1]} tick={{ fill: "#7c889c", fontSize: 11 }} />
                <Tooltip cursor={{ fill: "rgba(61,224,255,.05)" }} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                {["ROC-AUC", "F1", "Accuracy", "1 − Brier"].map((k, i) => <Bar key={k} dataKey={k} fill={["#f7931a", "#3de0ff", "#9b7bff", "#3ee89b"][i]} radius={[5, 5, 0, 0]} animationDuration={900} animationBegin={i * 150} />)}
              </BarChart>
            </ResponsiveContainer>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 8 }}>
              {models.map((m) => (
                <button key={m.model_id} className={`btn sm ${m.model_id === focus?.model_id ? "" : "ghost"}`} onClick={() => setFocusId(m.model_id)}>
                  {m.model_name}{m.model_id === selectedModelId && " ★"}
                </button>
              ))}
            </div>
          </Card>
          {focus && (
            <motion.div key={focus.model_id} className="grid-3" initial={{ opacity: 0 }} animate={{ opacity: 1 }}>
              <Card delay={0.05}>
                <div className="section-title"><h3>Feature importance</h3><span className="tag prediction">Permutation</span></div>
                <div className="hbar">{importance.slice(0, 8).map((f, i) => <HBar key={f.feature} label={fmt.label(f.feature)} value={Math.max(0, f.importance)} max={Math.max(...importance.map((x) => x.importance), 0.001)} display={f.importance.toFixed(3)} variant="cool" delay={i * 0.06} />)}</div>
              </Card>
              <Card delay={0.12}>
                <div className="section-title"><h3>Calibration</h3><span className="tag prediction">ECE {metric(focus.metrics.expected_calibration_error)}</span></div>
                <ResponsiveContainer width="100%" height={220}>
                  <LineChart data={calibration} margin={{ left: -20, right: 8 }}>
                    <CartesianGrid stroke="rgba(148,170,205,.1)" />
                    <XAxis dataKey="predicted" unit="%" tick={{ fill: "#7c889c", fontSize: 10 }} />
                    <YAxis domain={[0, 100]} tick={{ fill: "#7c889c", fontSize: 10 }} />
                    <Tooltip />
                    <Line dataKey="ideal" stroke="rgba(148,170,205,.4)" strokeDasharray="4 4" dot={false} name="Perfect" />
                    <Line dataKey="observed" stroke="#f7931a" strokeWidth={2.5} dot={{ r: 3, fill: "#f7931a" }} name="Observed" animationDuration={1400} />
                  </LineChart>
                </ResponsiveContainer>
              </Card>
              <Card delay={0.19}>
                <div className="section-title"><h3>Confusion matrix</h3><span className="tag prediction">Test split</span></div>
                {confusion && (
                  <div style={{ display: "grid", gridTemplateColumns: "auto 1fr 1fr", gap: 6, alignItems: "center", fontSize: 12 }}>
                    <span /><span className="subtle" style={{ textAlign: "center" }}>Pred fail</span><span className="subtle" style={{ textAlign: "center" }}>Pred success</span>
                    {confusion.map((row, r) => [
                      <span key={`l${r}`} className="subtle">{r ? "Actual success" : "Actual fail"}</span>,
                      ...row.map((v, c) => {
                        const total = confusion.flat().reduce((a, b) => a + b, 0) || 1;
                        const correct = r === c;
                        return <motion.div key={`${r}${c}`} initial={{ scale: 0, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} transition={{ delay: 0.2 + (r * 2 + c) * 0.1, type: "spring" }} style={{ aspectRatio: "1.4", borderRadius: 12, display: "grid", placeItems: "center", fontFamily: "var(--font-display)", fontSize: "1.4rem", fontWeight: 700, background: correct ? `rgba(62,232,155,${0.1 + (v / total) * 0.9})` : `rgba(255,93,115,${0.08 + (v / total) * 0.9})`, color: correct ? "#c9ffe6" : "#ffd0d6" }}>{v}</motion.div>;
                      }),
                    ])}
                  </div>
                )}
                <div className="kv" style={{ marginTop: 14 }}>
                  <span>Precision <b>{metric(focus.metrics.precision)}</b></span><span>Recall <b>{metric(focus.metrics.recall)}</b></span>
                  <span>ROC-AUC <b>{metric(focus.metrics.roc_auc)}</b></span><span>Brier <b>{metric(focus.metrics.brier_score)}</b></span>
                </div>
              </Card>
            </motion.div>
          )}
          <p className="subtle">Models are selected on validation metrics, and test metrics stay held out. Feature importance is permutation-based and descriptive, not causal. Labels come from a hidden simulation process, not historical Lightning outcomes.</p>
        </>
      )}
    </div>
  );
}
