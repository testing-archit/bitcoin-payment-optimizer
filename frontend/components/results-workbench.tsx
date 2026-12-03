"use client";
import { useEffect, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { ChevronDown, Download, TableProperties } from "lucide-react";
import { api, baseUrl, fmt } from "@/lib/api";
import type { ExperimentSummary } from "@/types/api";
import { AggregateChart } from "./aggregate-chart";
import { Card, EmptyState } from "./ui";

export function ResultsWorkbench() {
  const [experiments, setExperiments] = useState<ExperimentSummary[]>();
  const [open, setOpen] = useState<string>();
  const [error, setError] = useState<string>();
  useEffect(() => { api.experiments().then(setExperiments).catch((c) => setError(c instanceof Error ? c.message : "Unable to load experiments")); }, []);
  if (error) return <p className="message error">{error}</p>;
  if (!experiments) return <div className="stack">{[0, 1, 2].map((i) => <div key={i} className="shimmer" style={{ height: 70 }} />)}</div>;
  if (experiments.length === 0) return <EmptyState icon={<TableProperties size={40} />}>No saved results yet. Run an experiment to start the research record.</EmptyState>;
  return (
    <div className="stack">
      {experiments.map((e, i) => {
        const isOpen = open === e.experiment_id;
        return (
          <Card key={e.experiment_id} delay={Math.min(i * 0.05, 0.5)}>
            {/* A div, not a <button>: it contains download links, and links cannot be nested in buttons. */}
            <div role="button" tabIndex={0} aria-expanded={isOpen} onClick={() => setOpen(isOpen ? undefined : e.experiment_id)} onKeyDown={(ev) => { if (ev.target === ev.currentTarget && (ev.key === "Enter" || ev.key === " ")) { ev.preventDefault(); setOpen(isOpen ? undefined : e.experiment_id); } }} style={{ cursor: "pointer", display: "flex", width: "100%", alignItems: "center", gap: 14, flexWrap: "wrap" }}>
              <span className="tag plat" style={{ textTransform: "capitalize" }}>{e.experiment_type}</span>
              <b style={{ flex: 1 }}>{Object.keys(e.aggregate_metrics ?? {}).length} algorithms · {e.status}</b>
              <span className="subtle">{e.completed_at ? new Date(e.completed_at).toLocaleString() : "—"}</span>
              <a className="btn sm ghost" href={`${baseUrl}/api/experiments/${e.experiment_id}/export?format=json`} onClick={(ev) => ev.stopPropagation()}><Download size={13} />JSON</a>
              <a className="btn sm ghost" href={`${baseUrl}/api/experiments/${e.experiment_id}/export?format=csv`} onClick={(ev) => ev.stopPropagation()}><Download size={13} />CSV</a>
              <motion.span animate={{ rotate: isOpen ? 180 : 0 }}><ChevronDown size={18} /></motion.span>
            </div>
            <AnimatePresence>
              {isOpen && e.aggregate_metrics && (
                <motion.div initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }} style={{ overflow: "hidden" }}>
                  <div style={{ paddingTop: 18 }}><AggregateChart aggregates={e.aggregate_metrics} height={260} /></div>
                  <p className="scenario-id">{fmt.label(e.experiment_type)} · {e.experiment_id}</p>
                </motion.div>
              )}
            </AnimatePresence>
          </Card>
        );
      })}
    </div>
  );
}
