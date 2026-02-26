"""
Edge TTS service — wraps Microsoft Edge TTS (edge-tts library).
"""

import logging
from typing import List, Optional, AsyncGenerator

import edge_tts

logger = logging.getLogger(__name__)


class EdgeTTSService:
    """
    Singleton service for Microsoft Edge TTS synthesis.
    No local model — all synthesis is done via the Edge TTS cloud API.
    """

    _instance: Optional["EdgeTTSService"] = None
    _voices_cache: List[dict] = []

    def __new__(cls) -> "EdgeTTSService":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    @classmethod
    def get_instance(cls) -> "EdgeTTSService":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    async def initialize(self) -> None:
        """Pre-warm the voice list cache on startup."""
        logger.info("EdgeTTSService: Loading voice list from Microsoft...")
        try:
            voices = await edge_tts.list_voices()
            self._voices_cache = voices
            logger.info(f"EdgeTTSService: {len(voices)} voices loaded.")
        except Exception as e:
            logger.warning(f"EdgeTTSService: Could not pre-load voices: {e}")
            self._voices_cache = []

    async def list_voices(self) -> List[dict]:
        """Return cached voices, fetching if not yet loaded."""
        if not self._voices_cache:
            try:
                self._voices_cache = await edge_tts.list_voices()
            except Exception as e:
                logger.error(f"EdgeTTSService: Failed to fetch voices: {e}")
                return []
        return self._voices_cache

    async def generate(
        self,
        text: str,
        voice: str,
        rate: str = "+0%",
        volume: str = "+0%",
        pitch: str = "+0Hz",
    ) -> bytes:
        """
        Generate full MP3 audio for the given text.

        Returns:
            Raw MP3 bytes.
        """
        communicate = edge_tts.Communicate(text, voice, rate=rate, volume=volume, pitch=pitch)
        audio_data = bytearray()
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_data.extend(chunk["data"])
        if not audio_data:
            raise RuntimeError("Edge TTS returned no audio data.")
        return bytes(audio_data)

    async def stream_chunks(
        self,
        text: str,
        voice: str,
        rate: str = "+0%",
        volume: str = "+0%",
        pitch: str = "+0Hz",
    ) -> AsyncGenerator[bytes, None]:
        """
        Yield MP3 audio chunks as they arrive from Edge TTS.
        """
        communicate = edge_tts.Communicate(text, voice, rate=rate, volume=volume, pitch=pitch)
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                yield chunk["data"]

    @property
    def voices_cached(self) -> int:
        return len(self._voices_cache)


def get_tts_service() -> EdgeTTSService:
    return EdgeTTSService.get_instance()
