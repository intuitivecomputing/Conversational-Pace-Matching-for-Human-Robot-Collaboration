#!/usr/bin/env python3
from __future__ import annotations

import json
import threading
import time
from typing import Optional

import rclpy
from rclpy.callback_groups import MutuallyExclusiveCallbackGroup, ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from std_msgs.msg import Bool, MultiArrayDimension, String, UInt8MultiArray
from std_srvs.srv import Trigger

from conversation_runtime.audio_msg import stamped_pcm
from conversation_runtime.cost import TTS_TOKENS_PER_SECOND, PRICES

from pace_matching.credentials import DEFAULT_OPENAI_KEY_FILE, load_openai_key
from pace_matching.interjection_cache import InterjectionCache
from pace_matching.tts_stream import TtsStreamer

PUBLISH_CHUNK = 4800


class SpeechSynth(Node):
    def __init__(self) -> None:
        super().__init__("speech_synth")

        self.declare_parameter("api_key_file", DEFAULT_OPENAI_KEY_FILE)
        self.declare_parameter("tts_backend", "google")
        self.declare_parameter("google_voice", "en-US-Neural2-F")
        self.declare_parameter("speaking_rate", 1.0)
        self.declare_parameter("voice", "marin")
        self.declare_parameter("tts_model", "gpt-4o-mini-tts")
        self.declare_parameter("warm_cache", False)

        self._backend = str(self.get_parameter("tts_backend").value).lower()
        if self._backend == "google":
            from pace_matching.tts_stream import GoogleTtsStreamer
            self._streamer = GoogleTtsStreamer(
                voice=str(self.get_parameter("google_voice").value),
                base_rate=float(self.get_parameter("speaking_rate").value))
        else:
            self._api_key = self._load_api_key()
            self._streamer = TtsStreamer(
                self._api_key,
                model=str(self.get_parameter("tts_model").value),
                voice=str(self.get_parameter("voice").value))

        self._audio_epoch = 0
        self._speaking = False
        self._active_thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self._stats = {"utterances": 0, "cached": 0, "cancelled": 0, "errors": 0}
        self._tts_seconds = 0.0
        self._cached_seconds = 0.0
        self._first_chunk_ms: Optional[float] = None

        cb = ReentrantCallbackGroup()
        speak_cb = MutuallyExclusiveCallbackGroup()
        self.create_subscription(String, "speak_request", self._on_speak, 10,
                                 callback_group=speak_cb)
        self._pcm_pub = self.create_publisher(UInt8MultiArray, "rt_audio_out", 50)
        self._state_pub = self.create_publisher(Bool, "synth_active", 10)
        self._done_pub = self.create_publisher(String, "speech_done", 10)

        self.create_service(Trigger, "speech_cancel", self._on_cancel,
                            callback_group=cb)
        self._flush_client = self.create_client(Trigger, "rt_audio_flush",
                                                callback_group=cb)

        self._cache = InterjectionCache(self._streamer)
        threading.Thread(target=self._warm_connection, daemon=True).start()
        if bool(self.get_parameter("warm_cache").value):
            threading.Thread(target=self._warm, daemon=True).start()

        if self._backend == "google":
            self.get_logger().info(
                f"speech_synth ready (google tts, "
                f"voice={self.get_parameter('google_voice').value}, "
                f"base rate={float(self.get_parameter('speaking_rate').value)})")
        else:
            self.get_logger().info(
                f"speech_synth ready (voice={self.get_parameter('voice').value}, "
                f"model={self.get_parameter('tts_model').value})")

        self.declare_parameter("allow_duplicate", False)
        if not bool(self.get_parameter("allow_duplicate").value):
            self._dup_timer = self.create_timer(3.0, self._check_duplicate)

    def _check_duplicate(self) -> None:
        self._dup_timer.cancel()
        mine = self.get_name()
        if sum(1 for n, _ in self.get_node_names_and_namespaces()
               if n == mine) > 1:
            self.get_logger().fatal(
                f"another '{mine}' is already running — two synths stream into "
                "one sink and the audio interleaves (overlapping speech). "
                "Exiting. Use allow_duplicate:=true to override.")
            import os
            os._exit(2)


    def _load_api_key(self) -> str:
        return load_openai_key(str(self.get_parameter("api_key_file").value))

    def _warm(self) -> None:
        t0 = time.time()
        self._cache.warm(log=self.get_logger().info)
        self.get_logger().info(f"[cache] warm in {time.time()-t0:.1f}s")

    def _warm_connection(self) -> None:
        t0 = time.time()
        try:
            self._streamer.synthesize("Hi.")
            self.get_logger().info(f"[tts] connection warm ({time.time()-t0:.1f}s)")
        except Exception as exc:
            self.get_logger().warn(f"[tts] warm-up failed: {exc}")


    def _on_speak(self, msg: String) -> None:
        try:
            req = json.loads(msg.data)
        except (json.JSONDecodeError, TypeError):
            self.get_logger().warn("speak_request was not valid JSON")
            return

        kind = req.get("kind", "reply")
        text = (req.get("text") or "").strip()

        if kind == "backchannel":
            self._play_cached(self._cache.backchannel(), kind)
            return

        if not text:
            return

        token = self._streamer.new_token()
        with self._lock:
            self._audio_epoch += 1
        if self._speaking:
            if self._flush_client.service_is_ready():
                self._flush_client.call_async(Trigger.Request())
        thread = threading.Thread(
            target=self._speak, args=(text, req, token, kind), daemon=True)
        self._active_thread = thread
        thread.start()

    def _play_cached(self, entry, kind: str) -> None:
        if not entry:
            self.get_logger().warn(f"[{kind}] cache empty; skipping")
            return
        phrase, pcm = entry
        with self._lock:
            self._audio_epoch += 1
            epoch = self._audio_epoch
        self._set_active(True)
        self._publish_pcm(pcm, epoch)
        self._stats["cached"] += 1
        self.get_logger().info(f"[{kind}] {phrase!r} (cached, 0 ms)")
        self._finish(kind, phrase, cached=True)


    def _speak(self, text: str, req: dict, token: int, kind: str) -> None:
        instructions = req.get("instructions", "")
        speed = float(req.get("speed", 1.0))
        opener = req.get("opener")

        with self._lock:
            epoch = self._audio_epoch
        self._set_active(True)
        started = time.time()
        self._first_chunk_ms = None

        if kind == "interject" and opener is not False:
            entry = self._cache.opener()
            if entry:
                phrase, pcm = entry
                self._publish_pcm(pcm, epoch)
                self.get_logger().info(f"[interject] opener {phrase!r} (cached)")

        buf = bytearray()
        try:
            for chunk in self._streamer.stream(
                    text, token=token, instructions=instructions, speed=speed,
                    on_first_chunk=lambda: self._note_first(started)):
                buf.extend(chunk)
                while len(buf) >= PUBLISH_CHUNK:
                    self._publish_pcm(bytes(buf[:PUBLISH_CHUNK]), epoch)
                    del buf[:PUBLISH_CHUNK]
            if buf:
                self._publish_pcm(bytes(buf), epoch)
        except Exception as exc:
            self._stats["errors"] += 1
            self.get_logger().error(f"[{kind}] TTS failed: {exc}")
            self._finish(kind, text, error=str(exc))
            return

        if not self._streamer._live(token):
            self._stats["cancelled"] += 1
            self.get_logger().info(f"[{kind}] cancelled mid-utterance")
            self._finish(kind, text, cancelled=True)
            return

        self._stats["utterances"] += 1
        first = f"{self._first_chunk_ms:.0f}ms" if self._first_chunk_ms else "n/a"
        self.get_logger().info(f"[{kind}] {text[:60]!r} (first audio {first})")
        self._finish(kind, text)

    def _note_first(self, started: float) -> None:
        self._first_chunk_ms = (time.time() - started) * 1000.0

    def _publish_pcm(self, raw: bytes, epoch: int) -> None:
        if raw:
            self._tts_seconds += len(raw) / 2 / 24000.0
            self._pcm_pub.publish(
                stamped_pcm(UInt8MultiArray, MultiArrayDimension, raw, epoch))

    def _set_active(self, on: bool) -> None:
        if on != self._speaking:
            self._speaking = on
            self._state_pub.publish(Bool(data=on))

    def _finish(self, kind: str, text: str, *, cached: bool = False,
                cancelled: bool = False, error: Optional[str] = None) -> None:
        self._set_active(False)
        payload = {"kind": kind, "text": text, "cached": cached,
                   "cancelled": cancelled, "error": error,
                   "first_chunk_ms": self._first_chunk_ms, "time": time.time(),
                   "tts_seconds_total": round(self._tts_seconds, 2),
                   "tts_usd_total": round(
                       self._streamer.chars_synthesized / 1e6
                       * PRICES.get("google_tts_per_1M_chars", 16.0), 6)
                   if self._backend == "google" else round(
                       self._tts_seconds * TTS_TOKENS_PER_SECOND / 1e6
                       * PRICES["tts_audio_out"], 6)}
        self._done_pub.publish(String(data=json.dumps(payload, ensure_ascii=False)))


    def _on_cancel(self, request, response):
        self._streamer.cancel()
        with self._lock:
            self._audio_epoch += 1
        if self._flush_client.service_is_ready():
            self._flush_client.call_async(Trigger.Request())
        else:
            self.get_logger().warn("rt_audio_flush unavailable; queued audio will play on")
        self._set_active(False)
        response.success = True
        response.message = f"cancelled, epoch now {self._audio_epoch}"
        return response


    def destroy_node(self) -> bool:
        self._streamer.cancel()
        usd = self._tts_seconds * TTS_TOKENS_PER_SECOND / 1e6 * PRICES["tts_audio_out"]
        self.get_logger().info(
            f"speech_synth stats: {self._stats} | "
            f"{self._tts_seconds:.1f}s synthesized = ${usd:.4f} (derived)")
        return super().destroy_node()


def main(args: Optional[list] = None) -> None:
    rclpy.init(args=args)
    node = SpeechSynth()
    executor = MultiThreadedExecutor()
    executor.add_node(node)
    try:
        executor.spin()
    except KeyboardInterrupt:
        pass
    finally:
        executor.remove_node(node)
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
