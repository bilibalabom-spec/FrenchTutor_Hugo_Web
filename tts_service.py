from __future__ import annotations

import hashlib
from collections import OrderedDict
from typing import Any

import edge_tts

VOICE_PRESETS: dict[str, dict[str, str]] = {
    "vivienne_soft": {
        "id": "vivienne_soft",
        "label": "🎙️ 輕柔中音女聲 · Vivienne",
        "voice": "fr-FR-VivienneMultilingualNeural",
        "pitch": "-4Hz",
        "normal_rate": "-4%",
        "slow_rate": "-24%",
    },
    "denise_soft": {
        "id": "denise_soft",
        "label": "🎙️ 溫潤女聲 · Denise（巴黎）",
        "voice": "fr-FR-DeniseNeural",
        "pitch": "-4Hz",
        "normal_rate": "-4%",
        "slow_rate": "-24%",
    },
    "yvette_soft": {
        "id": "yvette_soft",
        "label": "🎙️ 親切女聲 · Yvette",
        "voice": "fr-FR-YvetteNeural",
        "pitch": "-3Hz",
        "normal_rate": "-3%",
        "slow_rate": "-23%",
    },
    "ariane_soft": {
        "id": "ariane_soft",
        "label": "🎙️ 慢板輕柔女聲 · Ariane",
        "voice": "fr-CH-ArianeNeural",
        "pitch": "-2Hz",
        "normal_rate": "-2%",
        "slow_rate": "-22%",
    },
    "henri_male": {
        "id": "henri_male",
        "label": "🎙️ 原版男聲 · Henri",
        "voice": "fr-FR-HenriNeural",
        "pitch": "+0Hz",
        "normal_rate": "+0%",
        "slow_rate": "-22%",
    },
}

DEFAULT_VOICE_ID = "vivienne_soft"
HUGO_VOICE = VOICE_PRESETS[DEFAULT_VOICE_ID]["voice"]

_MAX_CACHE_ITEMS = 40
_AUDIO_CACHE: OrderedDict[str, bytes] = OrderedDict()


def list_voice_presets() -> list[dict[str, str]]:
    return [{"id": v["id"], "label": v["label"], "voice": v["voice"]} for v in VOICE_PRESETS.values()]


async def synthesize_french_bytes(
    text: str,
    speed: str = "normal",
    voice_id: str | None = None,
) -> bytes:
    """Synthesize French speech directly in memory (zero filesystem writes for Vercel)."""
    cleaned = " ".join(text.strip().split())
    if not cleaned:
        raise ValueError("Empty text for TTS")

    preset: dict[str, Any] = VOICE_PRESETS.get(voice_id or DEFAULT_VOICE_ID, VOICE_PRESETS[DEFAULT_VOICE_ID])
    voice = preset["voice"]
    pitch = preset["pitch"]
    rate = preset["slow_rate"] if speed == "slow" else preset["normal_rate"]

    key = hashlib.sha256(f"{voice}|{pitch}|{rate}|{cleaned}".encode("utf-8")).hexdigest()[:24]
    if key in _AUDIO_CACHE:
        _AUDIO_CACHE.move_to_end(key)
        return _AUDIO_CACHE[key]

    communicate = edge_tts.Communicate(cleaned, voice=voice, rate=rate, pitch=pitch)
    buf = bytearray()
    async for chunk in communicate.stream():
        if chunk.get("type") == "audio":
            buf.extend(chunk["data"])

    audio_bytes = bytes(buf)
    if not audio_bytes:
        raise RuntimeError("TTS returned empty audio stream")

    _AUDIO_CACHE[key] = audio_bytes
    while len(_AUDIO_CACHE) > _MAX_CACHE_ITEMS:
        _AUDIO_CACHE.popitem(last=False)

    return audio_bytes
