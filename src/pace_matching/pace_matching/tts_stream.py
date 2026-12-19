from __future__ import annotations

import threading
import time
from typing import Callable, Iterator, Optional

import requests

SPEECH_URL = "https://api.openai.com/v1/audio/speech"
TTS_MODEL = "gpt-4o-mini-tts"
TTS_RATE = 24000
READ_CHUNK = 1024


class TtsStreamer:

    def __init__(self, api_key: str, *, model: str = TTS_MODEL,
                 voice: str = "marin", timeout: float = 8.0) -> None:
        if not api_key:
            raise ValueError("TtsStreamer needs an API key")
        self._key = api_key
        self._model = model
        self._voice = voice
        self._timeout = timeout
        self._lock = threading.Lock()
        self._token = 0
        self._http = requests.Session()


    def new_token(self) -> int:
        with self._lock:
            self._token += 1
            return self._token

    def cancel(self) -> None:
        with self._lock:
            self._token += 1

    def _live(self, token: int) -> bool:
        with self._lock:
            return token == self._token


    def stream(self, text: str, *, token: int, instructions: str = "",
               speed: float = 1.0,
               on_first_chunk: Optional[Callable[[], None]] = None) -> Iterator[bytes]:
        text = (text or "").strip()
        if not text:
            return

        body = {
            "model": self._model,
            "voice": self._voice,
            "input": text,
            "response_format": "pcm",
            "speed": float(speed),
        }
        if instructions:
            body["instructions"] = instructions

        headers = {"Authorization": f"Bearer {self._key}",
                   "Content-Type": "application/json"}

        first = True
        for attempt in (1, 2):
            try:
                with self._http.post(SPEECH_URL, json=body, headers=headers,
                                     stream=True,
                                     timeout=(4.0, self._timeout)) as resp:
                    if resp.status_code != 200:
                        raise RuntimeError(
                            f"TTS failed ({resp.status_code}): {resp.text[:200]}")
                    for chunk in resp.iter_content(chunk_size=READ_CHUNK):
                        if not self._live(token):
                            return
                        if not chunk:
                            continue
                        if first:
                            first = False
                            if on_first_chunk:
                                on_first_chunk()
                        yield chunk
                return
            except (requests.ConnectionError, requests.Timeout):
                if not first or attempt == 2 or not self._live(token):
                    raise

    def synthesize(self, text: str, *, instructions: str = "",
                   speed: float = 1.0) -> bytes:
        text = (text or "").strip()
        if not text:
            return b""

        body = {
            "model": self._model,
            "voice": self._voice,
            "input": text,
            "response_format": "pcm",
            "speed": float(speed),
        }
        if instructions:
            body["instructions"] = instructions

        last: Exception = RuntimeError("no attempts")
        for _ in (1, 2):
            try:
                resp = self._http.post(
                    SPEECH_URL, json=body,
                    headers={"Authorization": f"Bearer {self._key}",
                             "Content-Type": "application/json"},
                    timeout=(4.0, 15.0))
                if resp.status_code != 200:
                    raise RuntimeError(
                        f"TTS failed ({resp.status_code}): {resp.text[:200]}")
                return resp.content
            except (requests.ConnectionError, requests.Timeout) as exc:
                last = exc
        raise last


class GoogleTtsStreamer:

    def __init__(self, *, voice: str = "en-US-Neural2-F",
                 base_rate: float = 1.0) -> None:
        from google.cloud import texttospeech as gtts
        self._gtts = gtts
        self._client = gtts.TextToSpeechClient()
        self._voice = voice
        self._base_rate = float(base_rate)
        self._lock = threading.Lock()
        self._token = 0
        self.chars_synthesized = 0

    def new_token(self) -> int:
        with self._lock:
            self._token += 1
            return self._token

    def cancel(self) -> None:
        with self._lock:
            self._token += 1

    def _live(self, token: int) -> bool:
        with self._lock:
            return token == self._token


    def _synth(self, text: str, speed: float) -> bytes:
        rate = max(0.25, min(4.0, self._base_rate * float(speed or 1.0)))
        resp = self._client.synthesize_speech(
            input=self._gtts.SynthesisInput(text=text),
            voice=self._gtts.VoiceSelectionParams(
                language_code="-".join(self._voice.split("-")[:2]),
                name=self._voice),
            audio_config=self._gtts.AudioConfig(
                audio_encoding=self._gtts.AudioEncoding.LINEAR16,
                sample_rate_hertz=TTS_RATE, speaking_rate=rate))
        self.chars_synthesized += len(text)
        audio = resp.audio_content
        return audio[44:] if audio[:4] == b"RIFF" else audio

    def stream(self, text: str, *, token: int, instructions: str = "",
               speed: float = 1.0,
               on_first_chunk: Optional[Callable[[], None]] = None) -> Iterator[bytes]:
        text = (text or "").strip()
        if not text:
            return
        pcm = self._synth(text, speed)
        if not self._live(token):
            return
        LEAD_S = 1.0
        bytes_per_s = TTS_RATE * 2
        first = True
        started = time.monotonic()
        emitted = 0
        for off in range(0, len(pcm), READ_CHUNK):
            if not self._live(token):
                return
            if first:
                first = False
                if on_first_chunk:
                    on_first_chunk()
            chunk = pcm[off:off + READ_CHUNK]
            yield chunk
            emitted += len(chunk)
            ahead = emitted / bytes_per_s - (time.monotonic() - started)
            if ahead > LEAD_S + 0.25:
                time.sleep(ahead - LEAD_S - 0.05)

    def synthesize(self, text: str, *, instructions: str = "",
                   speed: float = 1.0) -> bytes:
        text = (text or "").strip()
        return self._synth(text, speed) if text else b""
