#!/usr/bin/env python3
from __future__ import annotations

import os
import threading
import time
from typing import Optional

import rclpy
from rclpy.callback_groups import MutuallyExclusiveCallbackGroup, ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from std_msgs.msg import Bool, UInt8MultiArray
from std_srvs.srv import Trigger

from conversation_runtime.resample import (
    MIC_RATE,
    api_to_mic,
    float_to_pcm16,
    mono_to_stereo_pcm16,
    pcm16_to_float,
)
from conversation_runtime.ring_buffer import PcmRingBuffer

OUT_RATE = MIC_RATE
OUT_CHANNELS = 2
SAMPLE_WIDTH = 2


class AudioSink(Node):
    def __init__(self) -> None:
        super().__init__("audio_sink")

        self.declare_parameter("null_sink", False)
        self.declare_parameter("device", "")
        self.declare_parameter("alsa_card", 2)
        self.declare_parameter("alsa_device", 0)
        self.declare_parameter("blocksize", 512)
        self.declare_parameter("max_buffer_s", 30.0)
        self.declare_parameter("speaking_tail_ms", 120.0)
        self.declare_parameter("state_period_s", 0.02)
        self.declare_parameter("flush_discard_ms", 250.0)
        self.declare_parameter("prebuffer_ms", 600.0)
        self.declare_parameter("adaptive_prebuffer", True)
        self.declare_parameter("max_prebuffer_ms", 1500.0)

        self._null = bool(self.get_parameter("null_sink").value)
        self._blocksize = int(self.get_parameter("blocksize").value)
        self._tail_s = float(self.get_parameter("speaking_tail_ms").value) / 1000.0

        max_bytes = int(float(self.get_parameter("max_buffer_s").value)
                        * OUT_RATE * SAMPLE_WIDTH * OUT_CHANNELS)
        self._buf = PcmRingBuffer(max_bytes=max_bytes)

        self._resampler = api_to_mic()
        self._resample_lock = threading.Lock()

        self._speaking = False
        self._grew = False
        self._last_nonempty = 0.0
        self._flushes = 0
        self._bytes_in = 0
        self._bytes_out = 0
        self._discard_until = 0.0
        self._discarded_msgs = 0
        self._discard_window = float(self.get_parameter("flush_discard_ms").value) / 1000.0
        self._min_epoch = 0
        self._max_epoch_seen = 0
        self._prebuffer_bytes = int(float(self.get_parameter("prebuffer_ms").value)
                                    / 1000.0 * OUT_RATE * SAMPLE_WIDTH * OUT_CHANNELS)
        self._playing = False
        self._underruns = 0
        self._dry_at = 0.0
        self._adaptive = bool(self.get_parameter("adaptive_prebuffer").value)
        self._max_prebuffer_bytes = int(
            float(self.get_parameter("max_prebuffer_ms").value)
            / 1000.0 * OUT_RATE * SAMPLE_WIDTH * OUT_CHANNELS)
        self._bytes_per_s = float(OUT_RATE * SAMPLE_WIDTH * OUT_CHANNELS)

        cb = ReentrantCallbackGroup()
        audio_cb = MutuallyExclusiveCallbackGroup()
        self.create_subscription(UInt8MultiArray, "rt_audio_out", self._on_audio, 50,
                                 callback_group=audio_cb)
        self._speaking_pub = self.create_publisher(Bool, "robot_speaking", 10)
        self.create_service(Trigger, "rt_audio_flush", self._on_flush, callback_group=cb)

        self._stream = None
        self._null_timer = None
        self._start_output()

        self.create_timer(float(self.get_parameter("state_period_s").value),
                          self._publish_state, callback_group=cb)
        self._publish_state(force=True)

        self.get_logger().info(
            f"audio_sink ready (out={OUT_RATE}Hz x{OUT_CHANNELS}, "
            f"{'NULL sink' if self._null else 'device'}, blocksize={self._blocksize}, "
            f"prebuffer={self._prebuffer_bytes} bytes)")

        self.declare_parameter("allow_duplicate", False)
        if not bool(self.get_parameter("allow_duplicate").value):
            self._dup_timer = self.create_timer(3.0, self._check_duplicate)

    def _check_duplicate(self) -> None:
        self._dup_timer.cancel()
        mine = self.get_name()
        if sum(1 for n, _ in self.get_node_names_and_namespaces()
               if n == mine) > 1:
            self.get_logger().fatal(
                f"another '{mine}' is already running — two sinks play every "
                "utterance on top of each other (garbled, overlapping audio). "
                "Exiting. Use allow_duplicate:=true to override.")
            import os
            os._exit(2)


    @staticmethod
    def _epoch_of(msg: UInt8MultiArray) -> Optional[int]:
        try:
            label = msg.layout.dim[0].label
        except (AttributeError, IndexError):
            return None
        if not label.startswith("epoch:"):
            return None
        try:
            return int(label.split(":", 1)[1])
        except ValueError:
            return None

    def _classify_dry_spell(self) -> None:
        if not self._dry_at:
            return
        import time as _t
        gap = _t.monotonic() - self._dry_at
        self._dry_at = 0.0
        if gap > 1.0:
            return
        self._underruns += 1
        if self._adaptive and self._prebuffer_bytes < self._max_prebuffer_bytes:
            self._prebuffer_bytes = min(
                self._max_prebuffer_bytes, int(self._prebuffer_bytes * 1.5))
            self._grew = True

    def _on_audio(self, msg: UInt8MultiArray) -> None:
        epoch = self._epoch_of(msg)

        if epoch is None:
            if time.time() < self._discard_until:
                self._discarded_msgs += 1
                return
        else:
            self._max_epoch_seen = max(self._max_epoch_seen, epoch)
            if epoch < self._min_epoch:
                self._discarded_msgs += 1
                return

        raw = bytes(bytearray(msg.data))
        if not raw:
            return

        generation = self._buf.generation

        with self._resample_lock:
            mono16 = self._resampler.process(pcm16_to_float(raw))

        if not self._buf.write_if_generation(mono_to_stereo_pcm16(float_to_pcm16(mono16)),
                                             generation):
            self._discarded_msgs += 1
            return
        self._bytes_in += len(raw)
        self._classify_dry_spell()


    def _on_flush(self, request, response):
        self._dry_at = 0.0
        self._discard_until = time.time() + self._discard_window
        self._min_epoch = self._max_epoch_seen + 1
        self._playing = False
        dropped = self._buf.flush()
        with self._resample_lock:
            self._resampler.reset()
        self._flushes += 1
        secs = dropped / float(OUT_RATE * SAMPLE_WIDTH * OUT_CHANNELS)
        self._publish_state(force=True)
        self.get_logger().info(f"[flush] dropped {dropped} bytes ({secs:.2f}s)")
        response.success = True
        response.message = f"dropped {dropped} bytes ({secs:.3f}s)"
        return response


    def _start_output(self) -> None:
        if self._null:
            period = self._blocksize / float(OUT_RATE)
            self._null_timer = self.create_timer(period, self._drain_null)
            return

        card = int(self.get_parameter("alsa_card").value)
        if card >= 0:
            os.environ["ALSA_PCM_CARD"] = str(card)
            os.environ["ALSA_PCM_DEVICE"] = str(int(self.get_parameter("alsa_device").value))
            self.get_logger().info(
                f"pinned ALSA card={os.environ['ALSA_PCM_CARD']} "
                f"device={os.environ['ALSA_PCM_DEVICE']}")

        try:
            import sounddevice as sd
        except Exception as exc:
            self.get_logger().error(f"sounddevice unavailable ({exc}); falling back to null sink")
            self._null = True
            self._start_output()
            return

        device = str(self.get_parameter("device").value) or None
        try:
            self._stream = sd.RawOutputStream(
                samplerate=OUT_RATE, blocksize=self._blocksize,
                device=device, channels=OUT_CHANNELS, dtype="int16",
                callback=self._device_callback,
            )
            self._stream.start()
            try:
                info = sd.query_devices(self._stream.device)
                self.get_logger().info(
                    f"output device: [{self._stream.device}] {info['name']!r} "
                    f"({info['max_output_channels']}ch)")
            except Exception:
                self.get_logger().info(f"output device index: {self._stream.device}")
        except Exception as exc:
            self.get_logger().error(
                f"could not open output device ({exc}); using null sink. "
                f"List devices with: python3 -c \"import sounddevice; print(sounddevice.query_devices())\"")
            self._stream = None
            self._null = True
            self._start_output()

    def _next_block(self, want: int) -> bytes:
        if not self._playing:
            if len(self._buf) < self._prebuffer_bytes:
                return b"\x00" * want
            self._playing = True

        chunk = self._buf.read(want)
        if len(chunk) < want:
            self._playing = False
            import time as _t
            self._dry_at = _t.monotonic()
            chunk += b"\x00" * (want - len(chunk))
        return chunk

    def _device_callback(self, outdata, frames, time_info, status) -> None:
        if status:
            self.get_logger().warn(f"output stream status: {status}")
        want = frames * OUT_CHANNELS * SAMPLE_WIDTH
        chunk = self._next_block(want)
        self._bytes_out += want
        outdata[:len(chunk)] = chunk

    def _drain_null(self) -> None:
        want = self._blocksize * OUT_CHANNELS * SAMPLE_WIDTH
        self._bytes_out += len(self._next_block(want))


    def _publish_state(self, force: bool = False) -> None:
        queued = len(self._buf)
        now = time.time()
        if queued > 0 or self._playing:
            self._last_nonempty = now

        speaking = queued > 0 or self._playing or (now - self._last_nonempty) < self._tail_s

        if speaking != self._speaking or force:
            self._speaking = speaking
            self._speaking_pub.publish(Bool(data=speaking))

        if self._grew:
            self._grew = False
            self.get_logger().warn(
                f"audio underrun ({self._underruns} total) — jitter buffer grown to "
                f"{self._prebuffer_bytes / self._bytes_per_s * 1000:.0f}ms")


    def destroy_node(self) -> bool:
        try:
            self._buf.flush()
            self._speaking_pub.publish(Bool(data=False))
            if self._stream is not None:
                self._stream.stop()
                self._stream.close()
        except Exception:
            pass
        self.get_logger().info(
            f"audio_sink stats: in={self._bytes_in}B out={self._bytes_out}B "
            f"flushes={self._flushes} overflow_dropped={self._buf.dropped_bytes}B "
            f"post_flush_discarded_msgs={self._discarded_msgs} "
            f"underruns={self._underruns}")
        return super().destroy_node()


def main(args: Optional[list] = None) -> None:
    rclpy.init(args=args)
    node = AudioSink()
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
