import { baseUrl } from "./api";

export type ChatTurn = { role: "user" | "assistant"; content: string };
export type AiStatus = { enabled: boolean; text_model: string; live_model: string; tts_model: string };

// FastAPI validation errors arrive as a list of {msg}; plain errors as a string.
function errorDetail(payload: { detail?: unknown }, fallback: string): string {
  const { detail } = payload;
  if (Array.isArray(detail)) return detail.map((d: { msg?: string }) => d.msg ?? "").filter(Boolean).join("; ") || fallback;
  return typeof detail === "string" ? detail : fallback;
}

// The TTS endpoint accepts at most 2000 characters; cut at a sentence boundary when possible.
export function speakableText(text: string, limit = 2000): string {
  const clean = text.replace(/[*#`_>]/g, "").replace(/\s+/g, " ").trim();
  if (clean.length <= limit) return clean;
  const cut = clean.slice(0, limit);
  const end = Math.max(cut.lastIndexOf(". "), cut.lastIndexOf("! "), cut.lastIndexOf("? "));
  return end > limit * 0.5 ? cut.slice(0, end + 1) : cut;
}

export const aiStatus = () => fetch(`${baseUrl}/api/ai/status`).then((r) => r.json() as Promise<AiStatus>);

export async function streamChat(
  body: { messages: ChatTurn[]; scenario_id?: string; mode?: "chat" | "narrate"; static_fee_rate_sat_vb?: number; client_view?: Record<string, unknown> },
  onText: (delta: string) => void,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch(`${baseUrl}/api/ai/chat`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal });
  if (!response.ok || !response.body) {
    const payload = await response.json().catch(() => ({}));
    throw new Error(errorDetail(payload, `AI request failed (${response.status})`));
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const events = buffer.split("\n\n");
    buffer = events.pop() ?? "";
    for (const event of events) {
      const line = event.trim();
      if (!line.startsWith("data:")) continue;
      const data = JSON.parse(line.slice(5));
      if (data.error) throw new Error(data.error);
      if (data.text) onText(data.text);
    }
  }
}

export async function speak(text: string): Promise<HTMLAudioElement> {
  const response = await fetch(`${baseUrl}/api/ai/speak`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text: speakableText(text) }) });
  if (!response.ok) throw new Error(errorDetail(await response.json().catch(() => ({})), "Speech failed"));
  const { mime_type, data } = await response.json();
  return new Audio(`data:${mime_type};base64,${data}`);
}

export const liveUrl = (scenarioId?: string) => `${baseUrl.replace(/^http/, "ws")}/api/ai/live${scenarioId ? `?scenario_id=${encodeURIComponent(scenarioId)}` : ""}`;
