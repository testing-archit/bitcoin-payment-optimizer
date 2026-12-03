"use client";
import { useEffect, useRef, useState } from "react";
import { usePathname } from "next/navigation";
import { AnimatePresence, motion } from "motion/react";
import { Bot, Send, Sparkles, Trash2, X } from "lucide-react";
import { aiStatus, streamChat, type AiStatus, type ChatTurn } from "@/lib/ai";
import { recallScenario } from "@/lib/api";
import { Segmented } from "../ui";
import { RichText } from "./rich-text";
import { VoiceLive } from "./voice-live";

const SUGGESTIONS: Record<string, string[]> = {
  "/compare": ["Why did PayGraph beat the traditional wallet?", "Where is the platform worse, and why is that acceptable?", "What would change with a higher fixed fee?"],
  "/optimizer": ["Explain the Pareto frontier in this scenario", "Why did the winner rank first?", "Which profile should a merchant use?"],
  "/utxo": ["Why does largest-first leak privacy?", "How does Branch-and-Bound avoid change?", "Compare the three coin selectors"],
  "/routing": ["Why was this Lightning route chosen?", "How does liquidity filtering work?", "BFS vs Dijkstra — what's the difference?"],
  "/ml": ["What does calibration (ECE) mean?", "Why is feature importance not causal?", "Which model is best and why?"],
  "/experiments": ["How do we keep comparisons fair?", "What does the 95% CI tell us?", "What is an ablation study?"],
  default: ["Summarise this project in 3 bullets", "How does PayGraph beat a traditional wallet here?", "Explain UTXOs like I'm new to Bitcoin"],
};

export function Copilot() {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const [tab, setTab] = useState<"chat" | "voice">("chat");
  const [status, setStatus] = useState<AiStatus>();
  const [messages, setMessages] = useState<ChatTurn[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const [scenarioId, setScenarioId] = useState("");
  const bodyRef = useRef<HTMLDivElement>(null);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => { aiStatus().then(setStatus).catch(() => setStatus(undefined)); }, []);
  useEffect(() => {
    const sync = () => setScenarioId(recallScenario());
    sync(); window.addEventListener("paygraph:scenario", sync);
    return () => window.removeEventListener("paygraph:scenario", sync);
  }, []);
  useEffect(() => { if (open) setScenarioId(recallScenario()); }, [open]);
  useEffect(() => { bodyRef.current?.scrollTo({ top: bodyRef.current.scrollHeight, behavior: "smooth" }); }, [messages]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setOpen((o) => !o); } if (e.key === "Escape") setOpen(false); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  async function send(text: string) {
    const question = text.trim(); if (!question || busy) return;
    const history: ChatTurn[] = [...messages, { role: "user", content: question }];
    const controller = new AbortController(); abortRef.current = controller;
    setMessages([...history, { role: "assistant", content: "" }]); setInput(""); setBusy(true); setError(undefined);
    let received = false;
    try {
      await streamChat({ messages: history, scenario_id: scenarioId || undefined, client_view: { page: pathname } }, (delta) => {
        received = true;
        setMessages((prev) => {
          const last = prev[prev.length - 1];
          if (!last || last.role !== "assistant") return prev;
          return [...prev.slice(0, -1), { role: "assistant", content: last.content + delta }];
        });
      }, controller.signal);
      if (!received && !controller.signal.aborted) throw new Error("Gemini returned an empty answer. Try rephrasing.");
    } catch (cause) {
      if (controller.signal.aborted) return;
      setError(cause instanceof Error ? cause.message : "AI unavailable");
      setMessages((prev) => (prev[prev.length - 1]?.content ? prev : prev.slice(0, -1)));
    } finally {
      if (abortRef.current === controller) { abortRef.current = null; setBusy(false); }
    }
  }
  function clearChat() { abortRef.current?.abort(); abortRef.current = null; setBusy(false); setError(undefined); setMessages([]); }

  const suggestions = SUGGESTIONS[Object.keys(SUGGESTIONS).find((k) => pathname.startsWith(k)) ?? "default"];
  const disabled = status && !status.enabled;

  return (
    <>
      <motion.button className="copilot-fab" onClick={() => setOpen((o) => !o)} aria-label="Open PayGraph AI copilot" title="PayGraph AI (⌘K)" whileHover={{ scale: 1.08, rotate: 12 }} whileTap={{ scale: 0.94 }} initial={{ scale: 0 }} animate={{ scale: 1 }} transition={{ type: "spring", delay: 0.6 }}>
        <AnimatePresence mode="wait" initial={false}>
          <motion.span key={open ? "x" : "bot"} initial={{ rotate: -90, opacity: 0 }} animate={{ rotate: 0, opacity: 1 }} exit={{ rotate: 90, opacity: 0 }} transition={{ duration: 0.18 }}>{open ? <X size={24} /> : <Sparkles size={24} />}</motion.span>
        </AnimatePresence>
      </motion.button>
      <AnimatePresence>
        {open && (
          <motion.aside className="copilot" initial={{ opacity: 0, y: 30, scale: 0.94, transformOrigin: "bottom right" }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: 20, scale: 0.96 }} transition={{ type: "spring", stiffness: 260, damping: 24 }} aria-label="PayGraph AI copilot">
            <div className="copilot-head">
              <span className="orb" />
              <div><strong>PayGraph AI</strong><small>{status ? `${tab === "voice" ? status.live_model : status.text_model} · grounded in simulator data` : "Connecting…"}</small></div>
              {messages.length > 0 && tab === "chat" && <button className="btn ghost sm" onClick={clearChat} aria-label="Clear chat" style={{ marginLeft: "auto" }}><Trash2 size={13} /></button>}
            </div>
            <div className="copilot-tabs" style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <Segmented id="copilot-tab" options={["chat", "voice"] as const} value={tab} onChange={setTab} />
              {scenarioId && <span className="context-chip" title={scenarioId}>● scenario {scenarioId.slice(0, 8)}</span>}
            </div>
            {tab === "chat" ? (
              <>
                <div className="copilot-body" ref={bodyRef}>
                  {disabled && <p className="message error">AI is disabled. Add GEMINI_API_KEY to backend/.env and restart the API.</p>}
                  {messages.length === 0 && !disabled && (
                    <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} style={{ display: "grid", gap: 12 }}>
                      <div className="bubble assistant"><Bot size={14} style={{ verticalAlign: -2, marginRight: 6 }} />Hi! Ask me anything about this page. I re-run your latest scenario on the server so my numbers come from the simulator. Press <span className="kbd">⌘K</span> to toggle me.</div>
                      <div className="suggestions">{suggestions.map((s) => <button key={s} onClick={() => send(s)}>{s}</button>)}</div>
                    </motion.div>
                  )}
                  {messages.map((m, i) => (
                    <motion.div key={i} className={`bubble ${m.role}`} initial={{ opacity: 0, y: 10, scale: 0.97 }} animate={{ opacity: 1, y: 0, scale: 1 }} transition={{ type: "spring", stiffness: 300, damping: 24 }}>
                      {m.role === "assistant" ? (m.content ? <><RichText text={m.content} />{busy && i === messages.length - 1 && <span className="caret" />}</> : <span className="eq">{[0, 1, 2, 3].map((k) => <i key={k} style={{ animationDelay: `${k * 0.12}s` }} />)}</span>) : m.content}
                    </motion.div>
                  ))}
                  {error && <p className="message error" style={{ margin: 0 }}>{error}</p>}
                </div>
                <form className="copilot-input" onSubmit={(e) => { e.preventDefault(); send(input); }}>
                  <input value={input} onChange={(e) => setInput(e.target.value)} placeholder="Ask about fees, routes, results…" disabled={disabled} autoFocus />
                  <button className="btn" type="submit" disabled={busy || !input.trim() || disabled} aria-label="Send"><Send size={15} /></button>
                </form>
              </>
            ) : (
              <div className="copilot-body" style={{ gridRow: "span 2" }}>
                {disabled ? <p className="message error">Voice is disabled. Add GEMINI_API_KEY to backend/.env.</p> : <VoiceLive scenarioId={scenarioId || undefined} />}
              </div>
            )}
          </motion.aside>
        )}
      </AnimatePresence>
    </>
  );
}
