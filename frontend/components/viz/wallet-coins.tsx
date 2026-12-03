"use client";
import { motion } from "motion/react";
import type { Utxo } from "@/types/api";

export function WalletCoins({ utxos, picked, max = 40 }: { utxos: Utxo[]; picked?: Set<string>; max?: number }) {
  const shown = [...utxos].sort((a, b) => b.value_sat - a.value_sat).slice(0, max);
  const top = shown[0]?.value_sat ?? 1;
  return (
    <div className="coin-grid">
      {shown.map((utxo, i) => {
        const size = 26 + Math.sqrt(utxo.value_sat / top) * 34;
        const key = `${utxo.txid}:${utxo.output_index}`;
        const state = picked ? (picked.has(key) ? "picked" : "dim") : "";
        return (
          <motion.div key={key} className={`coin ${state}`} style={{ width: size, height: size }} title={`${utxo.value_sat.toLocaleString()} sat · ${utxo.confirmations} conf · ${utxo.cluster_id}`}
            initial={{ scale: 0, rotate: -180, opacity: 0 }} animate={{ scale: picked && picked.has(key) ? 1.08 : 1, rotate: 0, opacity: 1 }} transition={{ type: "spring", stiffness: 260, damping: 18, delay: i * 0.025 }} whileHover={{ scale: 1.18, y: -4 }}>
            {size > 40 ? `${Math.round(utxo.value_sat / 1000)}k` : ""}
          </motion.div>
        );
      })}
    </div>
  );
}
