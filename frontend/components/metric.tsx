"use client";
import { motion } from "motion/react";
import { AnimatedNumber } from "./ui";

export function Metric({ label, value, note, numeric, format, accent, icon }: { label: string; value?: string | number; note?: string; numeric?: number; format?: (v: number) => string; accent?: boolean; icon?: React.ReactNode }) {
  return (
    <motion.dl className={`metric ${accent ? "accent" : ""}`} variants={{ hidden: { opacity: 0, y: 12 }, show: { opacity: 1, y: 0 } }} whileHover={{ y: -2 }}>
      <dt>{icon}{label}</dt>
      <dd>{numeric !== undefined ? <AnimatedNumber value={numeric} format={format} /> : value}</dd>
      {note && <small>{note}</small>}
    </motion.dl>
  );
}
