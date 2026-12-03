"use client";
import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { Loader2, Sparkles, Square, Volume2 } from "lucide-react";
import { speak, streamChat } from "@/lib/ai";
import { RichText } from "./rich-text";

/** Streams an AI explanation of the current result, with optional spoken playback. */
export function AiNarrator({ scenarioId, prompt, label = "Explain with AI", staticFee, clientView, compact }: { scenarioId?: string; prompt: string; label?: string; staticFee?: number; clientView?: Record<string, unknown>; compact?: boolean }) {
  const [text, setText] = useState("");
  const [state, setState] = useState<"idle" | "streaming" | "done">("idle");
  const [error, setError] = useState<string>();
  const [speaking, setSpeaking] = useState<"off" | "loading" | "playing">("off");
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  // Bumped whenever the narration is reset, so late audio from an old request is never played.
  const generation = useRef(0);

  function reset() {
    generation.current += 1;
    abortRef.current?.abort(); abortRef.current = null;
    audioRef.current?.pause(); audioRef.current = null;
    setSpeaking("off");
  }
  useEffect(() => reset, []);
  useEffect(() => { reset(); setText(""); setState("idle"); setError(undefined); }, [prompt, scenarioId, staticFee]);

  async function run() {
    reset();
    const controller = new AbortController(); abortRef.current = controller;
    setText(""); setError(undefined); setState("streaming");
    try {
      await streamChat({ messages: [{ role: "user", content: prompt }], scenario_id: scenarioId, mode: "narrate", static_fee_rate_sat_vb: staticFee, client_view: clientView }, (delta) => setText((t) => t + delta), controller.signal);
      setState("done");
    } catch (cause) {
      if ((cause as Error).name !== "AbortError") { setError(cause instanceof Error ? cause.message : "AI unavailable"); setState("idle"); }
    }
  }
  async function toggleSpeech() {
    if (speaking === "playing") { audioRef.current?.pause(); setSpeaking("off"); return; }
    const requested = generation.current;
    setSpeaking("loading");
    try {
      const audio = await speak(text);
      if (requested !== generation.current) return;
      audioRef.current = audio; audio.onended = () => setSpeaking("off");
      await audio.play(); setSpeaking("playing");
    } catch (cause) {
      if (requested !== generation.current) return;
      setError(cause instanceof Error ? cause.message : "Speech failed"); setSpeaking("off");
    }
  }

  return (
    <div className="ai-narrator">
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
        <motion.button className={`btn ai-btn ${compact ? "sm" : ""}`} onClick={run} disabled={state === "streaming"} whileTap={{ scale: 0.96 }}>
          {state === "streaming" ? <Loader2 size={15} style={{ animation: "spin .8s linear infinite" }} /> : <Sparkles size={15} />}
          {state === "done" ? "Regenerate" : label}
        </motion.button>
        {state === "done" && (
          <motion.button className="btn ghost sm" onClick={toggleSpeech} initial={{ opacity: 0, x: -6 }} animate={{ opacity: 1, x: 0 }} disabled={speaking === "loading"}>
            {speaking === "loading" ? <Loader2 size={14} style={{ animation: "spin .8s linear infinite" }} /> : speaking === "playing" ? <Square size={13} /> : <Volume2 size={14} />}
            {speaking === "playing" ? "Stop" : "Speak"}
          </motion.button>
        )}
        {speaking === "playing" && <span className="eq" aria-hidden="true">{[0, 1, 2, 3].map((i) => <i key={i} style={{ animationDelay: `${i * 0.12}s` }} />)}</span>}
      </div>
      <AnimatePresence>
        {(text || error) && (
          <motion.div className="ai-card" initial={{ opacity: 0, y: 8, height: 0 }} animate={{ opacity: 1, y: 0, height: "auto" }} exit={{ opacity: 0 }}>
            {error ? <span style={{ color: "#ffb0bb" }}>{error}</span> : <><RichText text={text} />{state === "streaming" && <span className="caret" />}</>}
            {!error && <div className="ai-foot">Gemini · grounded in simulator output · synthetic data</div>}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
