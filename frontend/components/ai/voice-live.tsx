"use client";
import { useEffect, useRef, useState } from "react";
import { motion } from "motion/react";
import { Loader2, Mic, MicOff, PhoneOff } from "lucide-react";
import { liveUrl } from "@/lib/ai";

type Line = { who: "you" | "ai"; text: string };
type Phase = "idle" | "connecting" | "listening" | "speaking" | "error";

const WORKLET = `class Capture extends AudioWorkletProcessor { process(inputs) { const ch = inputs[0] && inputs[0][0]; if (ch) this.port.postMessage(ch.slice(0)); return true; } } registerProcessor("pg-capture", Capture);`;

function toBase64(bytes: Uint8Array) { let s = ""; for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode(...bytes.subarray(i, i + 0x8000)); return btoa(s); }
function downsampleTo16k(input: Float32Array, rate: number): Int16Array {
  const ratio = rate / 16000; const length = Math.floor(input.length / ratio); const out = new Int16Array(length);
  for (let i = 0; i < length; i++) {
    const start = Math.floor(i * ratio); const end = Math.min(input.length, Math.floor((i + 1) * ratio));
    let sum = 0; for (let j = start; j < end; j++) sum += input[j];
    const v = Math.max(-1, Math.min(1, sum / Math.max(1, end - start))); out[i] = v < 0 ? v * 0x8000 : v * 0x7fff;
  }
  return out;
}

/** Real-time voice conversation with Gemini Live, proxied through the backend so the key stays server-side. */
export function VoiceLive({ scenarioId }: { scenarioId?: string }) {
  const [phase, setPhase] = useState<Phase>("idle");
  const [muted, setMuted] = useState(false);
  const [lines, setLines] = useState<Line[]>([]);
  const [error, setError] = useState<string>();
  const [level, setLevel] = useState(0);
  const refs = useRef<{ ws?: WebSocket; inCtx?: AudioContext; outCtx?: AudioContext; stream?: MediaStream; node?: AudioWorkletNode; inAnalyser?: AnalyserNode; outAnalyser?: AnalyserNode; nextTime: number; sources: Set<AudioBufferSourceNode>; pending: Int16Array[]; raf?: number; muted: boolean }>({ nextTime: 0, sources: new Set(), pending: [], muted: false });
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => () => stop(), []); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { refs.current.muted = muted; }, [muted]);
  useEffect(() => { scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" }); }, [lines]);

  function append(who: Line["who"], text: string) {
    setLines((prev) => {
      const last = prev[prev.length - 1];
      if (last && last.who === who) return [...prev.slice(0, -1), { who, text: last.text + text }];
      return [...prev, { who, text }];
    });
  }

  function stopPlayback() {
    const r = refs.current;
    r.sources.forEach((s) => { try { s.stop(); } catch { /* already stopped */ } });
    r.sources.clear(); r.nextTime = 0;
  }

  function play(b64: string) {
    const r = refs.current; const ctx = r.outCtx; if (!ctx || !r.outAnalyser) return;
    const bin = atob(b64); const pcm = new Int16Array(bin.length / 2);
    for (let i = 0; i < pcm.length; i++) pcm[i] = (bin.charCodeAt(i * 2) | (bin.charCodeAt(i * 2 + 1) << 8)) << 16 >> 16;
    const buffer = ctx.createBuffer(1, pcm.length, 24000); const ch = buffer.getChannelData(0);
    for (let i = 0; i < pcm.length; i++) ch[i] = pcm[i] / 0x8000;
    const source = ctx.createBufferSource(); source.buffer = buffer; source.connect(r.outAnalyser);
    const start = Math.max(ctx.currentTime + 0.03, r.nextTime); source.start(start); r.nextTime = start + buffer.duration;
    r.sources.add(source); source.onended = () => { r.sources.delete(source); if (r.sources.size === 0) setPhase((p) => (p === "speaking" ? "listening" : p)); };
    setPhase("speaking");
  }

  async function start() {
    setError(undefined); setLines([]); setPhase("connecting");
    const r = refs.current;
    try {
      r.stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 } });
      r.inCtx = new AudioContext(); r.outCtx = new AudioContext();
      // Contexts created after the permission prompt can start suspended (autoplay policy).
      await Promise.all([r.inCtx.resume(), r.outCtx.resume()]);
      const workletUrl = URL.createObjectURL(new Blob([WORKLET], { type: "application/javascript" }));
      await r.inCtx.audioWorklet.addModule(workletUrl); URL.revokeObjectURL(workletUrl);
      const source = r.inCtx.createMediaStreamSource(r.stream);
      r.inAnalyser = r.inCtx.createAnalyser(); r.inAnalyser.fftSize = 256; source.connect(r.inAnalyser);
      r.node = new AudioWorkletNode(r.inCtx, "pg-capture"); source.connect(r.node);
      // Route the capture node to a silent sink so the browser keeps pulling audio through it.
      const sink = r.inCtx.createGain(); sink.gain.value = 0; r.node.connect(sink).connect(r.inCtx.destination);
      r.outAnalyser = r.outCtx.createAnalyser(); r.outAnalyser.fftSize = 256; r.outAnalyser.connect(r.outCtx.destination);

      const ws = new WebSocket(liveUrl(scenarioId)); r.ws = ws;
      let chunk: number[] = []; const rate = r.inCtx.sampleRate;
      r.node.port.onmessage = (e: MessageEvent<Float32Array>) => {
        if (ws.readyState !== WebSocket.OPEN || r.muted) return;
        const pcm = downsampleTo16k(e.data, rate); for (const v of pcm) chunk.push(v);
        if (chunk.length >= 1600) { ws.send(JSON.stringify({ type: "audio", data: toBase64(new Uint8Array(new Int16Array(chunk).buffer)) })); chunk = []; }
      };
      ws.onmessage = (event) => {
        const m = JSON.parse(event.data);
        if (m.type === "ready") setPhase("listening");
        else if (m.type === "audio") play(m.data);
        else if (m.type === "transcript_in") append("you", m.text);
        else if (m.type === "transcript_out") append("ai", m.text.replace(/\*/g, ""));
        else if (m.type === "interrupted") { stopPlayback(); setPhase("listening"); }
        else if (m.type === "error") { setError(m.message); setPhase("error"); }
      };
      ws.onerror = () => { setError("Voice connection failed — is the backend running?"); setPhase("error"); };
      // A server-side close (Gemini session ended, backend restarted) must release the mic too.
      ws.onclose = () => { if (r.ws !== ws) return; stop(true); setPhase((p) => (p === "error" ? p : "idle")); };

      const data = new Uint8Array(128);
      const tick = () => {
        const analyser = r.sources.size ? r.outAnalyser : r.inAnalyser;
        if (analyser) { analyser.getByteTimeDomainData(data); let peak = 0; for (const v of data) peak = Math.max(peak, Math.abs(v - 128)); setLevel(peak / 128); }
        r.raf = requestAnimationFrame(tick);
      };
      tick();
    } catch (cause) {
      setError(cause instanceof DOMException && cause.name === "NotAllowedError" ? "Microphone permission was denied." : cause instanceof Error ? cause.message : "Unable to start voice");
      setPhase("error"); stop(true);
    }
  }

  function stop(keepPhase = false) {
    const r = refs.current;
    if (r.raf) cancelAnimationFrame(r.raf);
    stopPlayback();
    r.ws?.close(); r.stream?.getTracks().forEach((t) => t.stop());
    r.node?.disconnect(); r.inCtx?.close().catch(() => undefined); r.outCtx?.close().catch(() => undefined);
    Object.assign(r, { ws: undefined, stream: undefined, node: undefined, inCtx: undefined, outCtx: undefined, raf: undefined });
    setLevel(0);
    if (!keepPhase) setPhase("idle");
  }

  const active = phase === "listening" || phase === "speaking";
  const scale = 1 + Math.min(level * 1.6, 0.45);
  return (
    <div className="voice">
      <div className="voice-orb">
        {[0, 1, 2].map((i) => <motion.span key={i} className="halo" animate={active ? { scale: [1, 1.25 + i * 0.12], opacity: [0.6, 0] } : { scale: 1, opacity: 0.25 }} transition={active ? { duration: 2, repeat: Infinity, delay: i * 0.6, ease: "easeOut" } : {}} />)}
        <motion.div className={`core ${phase === "speaking" ? "speaking" : ""}`} animate={{ scale: active ? scale : phase === "connecting" ? [1, 1.06, 1] : 1 }} transition={phase === "connecting" ? { duration: 1, repeat: Infinity } : { type: "spring", stiffness: 300, damping: 18 }} />
      </div>
      <div>
        <strong style={{ fontFamily: "var(--font-display)" }}>{{ idle: "Talk to PayGraph", connecting: "Connecting to Gemini Live…", listening: muted ? "Muted" : "Listening — just speak", speaking: "Speaking… (interrupt anytime)", error: "Voice unavailable" }[phase]}</strong>
        <div className="subtle">{scenarioId ? "Grounded in your latest scenario's measured results" : "Generate a scenario to ground answers in real numbers"}</div>
      </div>
      <div style={{ display: "flex", gap: 8 }}>
        {!active && phase !== "connecting" && <button className="btn ai-btn" onClick={start}><Mic size={16} />Start voice</button>}
        {phase === "connecting" && <button className="btn ghost" disabled><Loader2 size={16} style={{ animation: "spin .8s linear infinite" }} />Connecting</button>}
        {active && <>
          <button className="btn ghost" onClick={() => setMuted((m) => !m)}>{muted ? <MicOff size={16} /> : <Mic size={16} />}{muted ? "Unmute" : "Mute"}</button>
          <button className="btn ghost" onClick={() => stop()} style={{ borderColor: "rgba(255,93,115,.5)" }}><PhoneOff size={16} />End</button>
        </>}
      </div>
      {error && <p className="message error" style={{ margin: 0, width: "100%" }}>{error}</p>}
      {lines.length > 0 && (
        <div className="transcript" ref={scrollRef}>
          {lines.map((l, i) => <motion.div key={i} className="line" initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }}><span className="who" style={{ color: l.who === "ai" ? "var(--violet)" : "var(--btc-2)" }}>{l.who === "ai" ? "PayGraph AI" : "You"}</span>{l.text}</motion.div>)}
        </div>
      )}
      {!lines.length && phase === "idle" && <p className="subtle" style={{ margin: 0 }}>Try asking: “Why did the platform choose Lightning?” or “What would happen if the mempool were congested?”</p>}
    </div>
  );
}
