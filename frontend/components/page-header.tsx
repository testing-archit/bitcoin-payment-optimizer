"use client";
import { AnimatePresence, motion } from "motion/react";
import { Sparkles } from "lucide-react";

export function PageHeader({ title, description, label = "Research workspace", accent }: { title: string; description: string; label?: string; accent?: string }) {
  return (
    <header className="page-header">
      <motion.span className="eyebrow" initial={{ opacity: 0, x: -12 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: 0.05 }}><Sparkles size={12} />{label}</motion.span>
      <motion.h1 initial={{ opacity: 0, y: 18 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.12, duration: 0.5, ease: [0.22, 1, 0.36, 1] }}>
        {title} {accent && <span className="gradient-text">{accent}</span>}
      </motion.h1>
      <motion.p initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.25 }}>{description}</motion.p>
    </header>
  );
}

export function StatusMessage({ error, children }: Readonly<{ error?: string; children?: React.ReactNode }>) {
  const content = error ?? children;
  return (
    <AnimatePresence>
      {content && (
        <motion.p key={error ? "e" : "m"} className={`message ${error ? "error" : ""}`} initial={{ opacity: 0, y: -6, height: 0 }} animate={{ opacity: 1, y: 0, height: "auto" }} exit={{ opacity: 0, height: 0 }}>
          {content}
        </motion.p>
      )}
    </AnimatePresence>
  );
}
