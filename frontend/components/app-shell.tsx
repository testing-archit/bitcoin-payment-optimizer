"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { motion } from "motion/react";
import { BarChart3, BrainCircuit, Bitcoin, CircleDollarSign, FlaskConical, LayoutDashboard, MonitorPlay, Network, Radio, Swords, TableProperties, WalletCards } from "lucide-react";
import { api } from "@/lib/api";
import { Copilot } from "./ai/copilot";

const groups = [
  { title: "Present", links: [
    { href: "/", label: "Overview", icon: LayoutDashboard },
    { href: "/demo", label: "Guided demo", icon: MonitorPlay, badge: "LIVE" },
    { href: "/compare", label: "Traditional vs Ours", icon: Swords, badge: "NEW" },
    { href: "/testnet", label: "Live testnet", icon: Radio, badge: "REAL" },
  ] },
  { title: "Workbench", links: [
    { href: "/scenarios", label: "Scenario builder", icon: FlaskConical },
    { href: "/optimizer", label: "Payment optimizer", icon: CircleDollarSign },
    { href: "/utxo", label: "UTXO analysis", icon: WalletCards },
    { href: "/routing", label: "Lightning routing", icon: Network },
    { href: "/ml", label: "ML models", icon: BrainCircuit },
  ] },
  { title: "Research", links: [
    { href: "/experiments", label: "Experiments", icon: BarChart3 },
    { href: "/results", label: "Results", icon: TableProperties },
  ] },
];

export function AppShell({ children }: Readonly<{ children: React.ReactNode }>) {
  const pathname = usePathname();
  const [online, setOnline] = useState<boolean | null>(null);
  useEffect(() => {
    const check = () => api.health().then(() => setOnline(true)).catch(() => setOnline(false));
    check();
    const id = setInterval(check, 15000);
    return () => clearInterval(id);
  }, []);
  return (
    <div className="app-frame">
      <aside className="sidebar">
        <Link href="/" className="wordmark">
          <motion.span className="logo" whileHover={{ rotate: 360 }} transition={{ duration: 0.8 }}><Bitcoin size={22} strokeWidth={2.4} /></motion.span>
          <span><strong>PayGraph</strong><small>Payment optimizer</small></span>
        </Link>
        {groups.map((group) => (
          <div key={group.title}>
            <div className="nav-section">{group.title}</div>
            <nav aria-label={group.title}>
              {group.links.map(({ href, label, icon: Icon, badge }) => {
                const active = href === "/" ? pathname === "/" : pathname.startsWith(href);
                return (
                  <Link href={href} key={href} className={`nav-link ${active ? "active" : ""}`}>
                    {active && <motion.span layoutId="nav-pill" className="nav-pill" transition={{ type: "spring", stiffness: 420, damping: 34 }} />}
                    <Icon size={17} /><span>{label}</span>
                    {badge && <span className="new-badge">{badge}</span>}
                  </Link>
                );
              })}
            </nav>
          </div>
        ))}
        <div className="status-card">
          <div className="row"><span className={`pulse-dot ${online === false ? "off" : ""}`} />{online === false ? "API offline" : "Simulation engine"}</div>
          {online === false ? "Start the FastAPI backend on port 8000." : "Synthetic simulation · live mode signs on test networks only."}
        </div>
      </aside>
      <main className="content">
        <motion.div key={pathname} initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.4, ease: [0.22, 1, 0.36, 1] }}>
          {children}
        </motion.div>
      </main>
      <Copilot />
    </div>
  );
}
