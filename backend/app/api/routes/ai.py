"""Gemini-backed copilot, narrator, TTS and Live voice proxy. The API key never leaves the server."""

import asyncio
import base64
import io
import json
import re
import wave
import logging
from collections.abc import AsyncIterator
from typing import Any, Literal

import httpx
import websockets
from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.repository import ScenarioRepository
from app.database.session import SessionLocal, get_db
from app.services.ai_context import NARRATOR_PROMPT, SYSTEM_PROMPT, build_scenario_context, render_context

router = APIRouter(prefix="/ai", tags=["ai"])
logger = logging.getLogger(__name__)

GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"
LIVE_URL = "wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent"


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=8000)


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=40)
    scenario_id: str | None = None
    static_fee_rate_sat_vb: float = Field(default=10.0, gt=0, le=1000)
    mode: Literal["chat", "narrate"] = "chat"
    client_view: dict[str, Any] | None = None


class SpeakRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


def _api_key() -> str:
    key = get_settings().gemini_api_key
    if not key:
        raise HTTPException(status_code=503, detail="AI features are disabled: set GEMINI_API_KEY in backend/.env")
    return key


def _context_for(scenario_id: str | None, static_fee: float, database: Session) -> dict[str, Any] | None:
    if not scenario_id:
        return None
    scenario = ScenarioRepository(database).get(scenario_id)
    if scenario is None:
        raise HTTPException(status_code=404, detail="Scenario not found")
    return build_scenario_context(scenario, static_fee)


@router.get("/status")
def ai_status() -> dict[str, Any]:
    settings = get_settings()
    return {
        "enabled": bool(settings.gemini_api_key),
        "text_model": settings.gemini_text_model,
        "live_model": settings.gemini_live_model,
        "tts_model": settings.gemini_tts_model,
    }


async def _stream_gemini(key: str, body: dict[str, Any]) -> AsyncIterator[str]:
    url = f"{GEMINI_BASE}/models/{get_settings().gemini_text_model}:streamGenerateContent?alt=sse"
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(60.0, connect=10.0)) as client:
            async with client.stream("POST", url, json=body, headers={"x-goog-api-key": key}) as response:
                if response.status_code != 200:
                    detail = (await response.aread()).decode(errors="replace")[:400]
                    logger.warning("Gemini error %s: %s", response.status_code, detail)
                    yield _sse({"error": f"Gemini request failed ({response.status_code})"})
                    return
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    try:
                        chunk = json.loads(line[5:].strip() or "{}")
                    except json.JSONDecodeError:
                        logger.warning("Skipping malformed Gemini stream line")
                        continue
                    for candidate in chunk.get("candidates", []):
                        for part in candidate.get("content", {}).get("parts", []):
                            if part.get("text") and not part.get("thought"):
                                yield _sse({"text": part["text"]})
    except httpx.HTTPError as error:
        logger.warning("Gemini transport error: %s", error)
        yield _sse({"error": "Could not reach Gemini"})
    yield _sse({"done": True})


def _as_wav(mime_type: str, data_b64: str) -> tuple[str, str]:
    """Browsers cannot play raw PCM (audio/L16); wrap it in a WAV container when needed."""
    if not re.match(r"audio/(l16|pcm)", mime_type, re.IGNORECASE):
        return mime_type, data_b64
    rate_match = re.search(r"rate=(\d+)", mime_type)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(int(rate_match.group(1)) if rate_match else 24000)
        wav.writeframes(base64.b64decode(data_b64))
    return "audio/wav", base64.b64encode(buffer.getvalue()).decode()


def _sse(payload: dict[str, Any]) -> str:
    return f"data: {json.dumps(payload)}\n\n"


@router.post("/chat")
async def chat(request: ChatRequest, database: Session = Depends(get_db)) -> StreamingResponse:
    """Stream a grounded answer; the scenario is re-run server-side so numbers come from the simulator."""
    key = _api_key()
    context = _context_for(request.scenario_id, request.static_fee_rate_sat_vb, database)
    system = (NARRATOR_PROMPT if request.mode == "narrate" else SYSTEM_PROMPT) + "\n\n" + render_context(context, request.client_view)
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [
            {"role": "model" if m.role == "assistant" else "user", "parts": [{"text": m.content}]}
            for m in request.messages
        ],
        "generationConfig": {"temperature": 0.6, "maxOutputTokens": 4096, "thinkingConfig": {"thinkingLevel": "low"}},
    }
    return StreamingResponse(
        _stream_gemini(key, body),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/speak")
async def speak(request: SpeakRequest) -> dict[str, str]:
    """Synthesize narration audio with the Gemini TTS model; returns base64 WAV."""
    key = _api_key()
    settings = get_settings()
    body = {
        "contents": [{"parts": [{"text": f"Read this aloud as a confident, friendly presenter:\n{request.text}"}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": settings.gemini_tts_voice}}},
        },
    }
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                f"{GEMINI_BASE}/models/{settings.gemini_tts_model}:generateContent",
                json=body,
                headers={"x-goog-api-key": key},
            )
    except httpx.HTTPError as error:
        raise HTTPException(status_code=502, detail="Could not reach Gemini TTS") from error
    if response.status_code != 200:
        raise HTTPException(status_code=502, detail=f"Gemini TTS failed ({response.status_code})")
    try:
        part = response.json()["candidates"][0]["content"]["parts"][0]["inlineData"]
        mime_type, data = _as_wav(part["mimeType"], part["data"])
        return {"mime_type": mime_type, "data": data}
    except (KeyError, IndexError, TypeError, ValueError) as error:
        raise HTTPException(status_code=502, detail="Gemini TTS returned no audio for this text") from error


@router.websocket("/live")
async def live(websocket: WebSocket) -> None:
    """Relay a browser voice session to Gemini Live so the key stays server-side.

    Client → server JSON: {"type": "audio", "data": <b64 pcm16 16kHz>} | {"type": "text", "text": str}
    | {"type": "audio_end"}. Server → client JSON: ready, audio, transcript_in, transcript_out,
    turn_complete, interrupted, error.
    """
    await websocket.accept()
    settings = get_settings()
    if not settings.gemini_api_key:
        await websocket.send_json({"type": "error", "message": "Set GEMINI_API_KEY in backend/.env to enable voice"})
        await websocket.close()
        return
    context = None
    scenario_id = websocket.query_params.get("scenario_id")
    if scenario_id:
        with SessionLocal() as database:
            scenario = ScenarioRepository(database).get(scenario_id)
            if scenario is not None:
                context = build_scenario_context(scenario)
    system = (
        SYSTEM_PROMPT
        + "\nYou are speaking out loud in a live voice conversation: answer in 2-4 short spoken sentences, "
        "round numbers naturally, never use markdown symbols, never read JSON or IDs aloud.\n\n"
        + render_context(context)
    )
    setup = {
        "setup": {
            "model": f"models/{settings.gemini_live_model}",
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": settings.gemini_tts_voice}}},
            },
            "systemInstruction": {"parts": [{"text": system}]},
            "inputAudioTranscription": {},
            "outputAudioTranscription": {},
        }
    }
    try:
        async with websockets.connect(
            LIVE_URL, additional_headers={"x-goog-api-key": settings.gemini_api_key}, max_size=None
        ) as upstream:
            await upstream.send(json.dumps(setup))
            json.loads(await upstream.recv())
            await websocket.send_json({"type": "ready", "model": settings.gemini_live_model, "grounded": context is not None})

            async def client_to_gemini() -> None:
                while True:
                    message = await websocket.receive_json()
                    kind = message.get("type")
                    if kind == "audio":
                        await upstream.send(json.dumps({"realtimeInput": {"audio": {"data": message["data"], "mimeType": "audio/pcm;rate=16000"}}}))
                    elif kind == "text" and message.get("text"):
                        await upstream.send(json.dumps({"realtimeInput": {"text": message["text"][:2000]}}))
                    elif kind == "audio_end":
                        await upstream.send(json.dumps({"realtimeInput": {"audioStreamEnd": True}}))

            async def gemini_to_client() -> None:
                async for raw in upstream:
                    message = json.loads(raw)
                    content = message.get("serverContent")
                    if not content:
                        continue
                    for part in content.get("modelTurn", {}).get("parts", []):
                        inline = part.get("inlineData")
                        if inline and inline.get("mimeType", "").startswith("audio/pcm"):
                            await websocket.send_json({"type": "audio", "data": inline["data"], "mime": inline["mimeType"]})
                    if content.get("inputTranscription", {}).get("text"):
                        await websocket.send_json({"type": "transcript_in", "text": content["inputTranscription"]["text"]})
                    if content.get("outputTranscription", {}).get("text"):
                        await websocket.send_json({"type": "transcript_out", "text": content["outputTranscription"]["text"]})
                    if content.get("interrupted"):
                        await websocket.send_json({"type": "interrupted"})
                    if content.get("turnComplete"):
                        await websocket.send_json({"type": "turn_complete"})

            tasks = [asyncio.create_task(client_to_gemini()), asyncio.create_task(gemini_to_client())]
            done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in pending:
                task.cancel()
            for task in done:
                error = task.exception()
                if error and not isinstance(error, WebSocketDisconnect):
                    raise error
    except WebSocketDisconnect:
        return
    except (websockets.WebSocketException, OSError) as error:
        logger.warning("Gemini Live session ended: %s", error)
        try:
            await websocket.send_json({"type": "error", "message": "Gemini Live connection closed"})
        except RuntimeError:
            pass
    try:
        await websocket.close()
    except RuntimeError:
        pass
