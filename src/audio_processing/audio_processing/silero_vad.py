#!/usr/bin/env python3
import numpy as np
import rclpy
import torch
from rclpy.node import Node
from std_msgs.msg import Bool, Float32MultiArray

from silero_vad import get_speech_timestamps, load_silero_vad

WINDOW = 512


class SileroVADNode(Node):

    def __init__(self):
        super().__init__('silero_vad')

        self.declare_parameter('streaming_mode', True)
        self.declare_parameter('threshold', 0.5)
        self.declare_parameter('confirm_windows', 3)
        self.declare_parameter('hangover_s', 0.5)
        self.streaming_mode = bool(self.get_parameter('streaming_mode').value)
        self.threshold = float(self.get_parameter('threshold').value)
        self.confirm_windows = int(self.get_parameter('confirm_windows').value)
        self.hangover_s = float(self.get_parameter('hangover_s').value)

        self.subscription = self.create_subscription(
            Float32MultiArray,
            'mic_audio',
            self.audio_callback,
            10
        )
        self.publisher_ = self.create_publisher(Bool, 'vad_result', 10)
        self.raw_publisher = self.create_publisher(Bool, 'vad_raw', 10)

        self.model = load_silero_vad(onnx=True)
        self.sample_rate = 16000

        self.min_samples = self.sample_rate
        self.audio_buffer = []
        self.last_speech_state = None

        self._buf = np.zeros(0, dtype=np.float32)
        self._consec = 0
        self._raw = False
        self._debounced = False
        self._last_speech_t = 0.0

        mode = (f'streaming (32 ms windows, confirm={self.confirm_windows}, '
                f'hangover={self.hangover_s}s)'
                if self.streaming_mode else 'legacy (1 s chunks)')
        self.get_logger().info(f'Silero VAD node is ready — {mode}.')

    def audio_callback(self, msg: Float32MultiArray):
        if self.streaming_mode:
            self._stream(msg)
        else:
            self._legacy(msg)

    def _stream(self, msg: Float32MultiArray):
        data = np.asarray(msg.data, dtype=np.float32)
        if data.size:
            self._buf = np.concatenate([self._buf, data])
        now = self.get_clock().now().nanoseconds / 1e9

        while len(self._buf) >= WINDOW:
            win = self._buf[:WINDOW]
            self._buf = self._buf[WINDOW:]
            prob = float(self.model(torch.from_numpy(win), self.sample_rate))

            if prob >= self.threshold:
                self._consec += 1
                if self._consec >= self.confirm_windows:
                    self._raw = True
                    self._debounced = True
                    self._last_speech_t = now
            else:
                self._consec = 0
                self._raw = False
                if self._debounced and now - self._last_speech_t >= self.hangover_s:
                    self._debounced = False

            self.raw_publisher.publish(Bool(data=self._raw))
            self.publisher_.publish(Bool(data=self._debounced))

            if self._debounced != self.last_speech_state:
                self.get_logger().info(f'Speech detected: {self._debounced}')
                self.last_speech_state = self._debounced

    def _legacy(self, msg: Float32MultiArray):
        self.audio_buffer.extend(msg.data)

        if len(self.audio_buffer) >= self.min_samples:
            audio = np.array(
                self.audio_buffer[:self.min_samples], dtype=np.float32)
            self.audio_buffer = self.audio_buffer[self.min_samples:]

            speech_ts = get_speech_timestamps(
                audio, self.model, sampling_rate=self.sample_rate,
                return_seconds=False)
            speech_detected = len(speech_ts) > 0

            if speech_detected != self.last_speech_state:
                self.get_logger().info(f"Speech detected: {speech_detected}")
                self.last_speech_state = speech_detected

            self.publisher_.publish(Bool(data=speech_detected))
            self.raw_publisher.publish(Bool(data=speech_detected))


def main(args=None):
    rclpy.init(args=args)
    node = SileroVADNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        node.get_logger().info('Shutdown request (Ctrl-C).')
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
