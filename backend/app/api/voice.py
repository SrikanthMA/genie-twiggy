"""Speech to text for voice ordering, for browsers that have no speech recognition of their own.

The browser records a short clip and posts it here; we pass it to the configured Whisper-style endpoint
(STT_BASE_URL: Groq, OpenAI, or a Whisper server on your own machine) and return the words. The audio is
not stored. With STT_BASE_URL blank this is switched off and the app uses the browser's own recognition.
"""

import logging
from typing import Annotated

import httpx
from fastapi import APIRouter, File, Form, UploadFile

from ..config import get_settings
from ..errors import CommerceError
from .deps import CurrentUser, rate_limit

log = logging.getLogger("genie")
router = APIRouter(prefix="/api/voice")

MAX_BYTES = 8 * 1024 * 1024  # about two minutes of compressed speech
LANGUAGES = {"en", "hi", "kn"}
# Whisper spells food words better when it has seen them.
HINT = "Ordering food in English, Hindi, Hinglish or Kannada: masala dosa, biryani, paneer tikka, idli, vada pav, rupees."


@router.get("/status")
def status() -> dict:
    return {"transcription": get_settings().stt_on}


@router.post("/transcribe", dependencies=[rate_limit("voice", 30, 60)])
async def transcribe(_: CurrentUser, audio: Annotated[UploadFile, File()], language: Annotated[str, Form()] = "") -> dict:
    s = get_settings()
    if not s.stt_on:
        raise CommerceError("VOICE_OFF", "Voice transcription isn't set up on this server. Use your browser's microphone button or type.", 503)
    data = await audio.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise CommerceError("AUDIO_TOO_LONG", "That recording is too long. Keep it under two minutes.", 413)
    if len(data) < 800:
        raise CommerceError("AUDIO_EMPTY", "I didn't catch anything. Try again a little closer to the microphone.", 422)
    kind = (audio.content_type or "audio/webm").split(";")[0]
    if not kind.startswith("audio/") and kind != "video/webm":
        raise CommerceError("NOT_AUDIO", "That file isn't audio.", 415)
    form = {"model": s.stt_model, "response_format": "json", "temperature": "0", "prompt": HINT}
    if language in LANGUAGES:
        form["language"] = language
    headers = {"Authorization": f"Bearer {s.stt_api_key}"} if s.stt_api_key else {}
    try:
        async with httpx.AsyncClient(timeout=60, headers=headers) as http:
            r = await http.post(s.stt_base_url.rstrip("/") + "/audio/transcriptions", data=form,
                                files={"file": (audio.filename or "speech.webm", data, kind)})
    except httpx.HTTPError as e:
        log.warning("transcription unreachable: %s", e)
        raise CommerceError("VOICE_UNAVAILABLE", "Voice transcription isn't answering right now. Type your message instead.", 502) from e
    if r.status_code != 200:
        log.warning("transcription failed: HTTP %s %s", r.status_code, r.text[:200])
        raise CommerceError("VOICE_UNAVAILABLE", "Voice transcription isn't answering right now. Type your message instead.", 502)
    text = (r.json().get("text") or "").strip()
    return {"text": text}
