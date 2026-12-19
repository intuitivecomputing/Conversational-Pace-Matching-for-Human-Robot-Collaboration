#!/usr/bin/env python3
import threading
from collections import deque
from pathlib import Path

import numpy as np
import rclpy
from rclpy.node import Node
from std_msgs.msg import Bool, Float32MultiArray, String

from audio_processing.turn_predictor import TurnPredictor


class TurnEndDetectorNode(Node):

    def __init__(self):
        super().__init__('turn_end_detector')

        self.declare_parameter('pre_speech_ms', 200)
        self.declare_parameter('stop_ms', 300)
        self.declare_parameter('vad_topic', 'vad_raw')
        self.declare_parameter('max_duration_sec', 8)
        self.declare_parameter(
            'model_path',
            '/root/m_ws/src/audio_processing/models/smart-turn-v3.2-cpu.onnx',
        )

        self.sample_rate = 16000
        self.chunk_size = 512

        chunk_ms = (self.chunk_size / self.sample_rate) * 1000.0
        self.pre_chunks = int(np.ceil(self.get_parameter('pre_speech_ms').value / chunk_ms))
        self.stop_chunks = int(np.ceil(self.get_parameter('stop_ms').value / chunk_ms))
        self.max_chunks = int(np.ceil(
            self.get_parameter('max_duration_sec').value
            / (self.chunk_size / self.sample_rate)))

        self.pre_buffer = deque(maxlen=self.pre_chunks)
        self.segment_buffer = []
        self.speech_active = False
        self.trailing_silence = 0
        self.chunks_since_trigger = 0
        self.audio_chunk_buffer = []

        model_path = str(self.get_parameter('model_path').value)
        if not Path(model_path).exists():
            raise FileNotFoundError(f"Turn-end model not found: {model_path}")
        self.predictor = TurnPredictor(model_path)
        self.get_logger().info(f'Loaded turn-end model: {model_path}')

        self.turn_pub = self.create_publisher(String, 'turn_completion', 10)

        self._expected_s = 1.0
        self._infer_lock = threading.Lock()
        threading.Thread(target=self._warm, daemon=True).start()

        self.audio_sub = self.create_subscription(
            Float32MultiArray, 'mic_audio', self.audio_callback, 10)
        self.vad_sub = self.create_subscription(
            Bool, str(self.get_parameter('vad_topic').value),
            self.vad_callback, 10)
        self.speaking_sub = self.create_subscription(
            Bool, 'robot_speaking', self.robot_speaking_callback, 10)

        self.current_vad_state = False
        self.robot_speaking = False
        self.get_logger().info('Turn End Detector node ready.')


    def _warm(self):
        import time
        dummy = np.zeros(self.sample_rate * 2, dtype=np.float32)
        try:
            t0 = time.time()
            self.predictor.predict(dummy)
            t1 = time.time()
            self.predictor.predict(dummy)
            self._expected_s = round(time.time() - t1, 2)
            self.get_logger().info(
                f'model warm: first {t1 - t0:.2f}s, steady {self._expected_s:.2f}s '
                f'(advertised in pending messages)')
        except Exception as exc:
            self.get_logger().warn(f'warm-up failed: {exc}')


    def audio_callback(self, msg: Float32MultiArray):
        if not self.robot_speaking:
            self.audio_chunk_buffer.extend(list(msg.data))

    def robot_speaking_callback(self, msg: Bool):
        was_speaking = self.robot_speaking
        self.robot_speaking = msg.data
        if was_speaking and not self.robot_speaking:
            self.audio_chunk_buffer.clear()
            self.segment_buffer.clear()
            self.speech_active = False
            self.trailing_silence = 0
            self.chunks_since_trigger = 0
            self.pre_buffer.clear()
            self.get_logger().info('Robot finished speaking - cleared buffers for new user turn')

    def vad_callback(self, msg: Bool):
        if self.robot_speaking:
            return
        self.current_vad_state = msg.data
        while len(self.audio_chunk_buffer) >= self.chunk_size:
            chunk = np.array(self.audio_chunk_buffer[:self.chunk_size], dtype=np.float32)
            self.audio_chunk_buffer = self.audio_chunk_buffer[self.chunk_size:]
            self._process_chunk(chunk)


    def _process_chunk(self, chunk: np.ndarray):
        is_speech = self.current_vad_state

        if not self.speech_active:
            self.pre_buffer.append(chunk)
            if is_speech:
                self.segment_buffer = list(self.pre_buffer)
                self.segment_buffer.append(chunk)
                self.speech_active = True
                self.trailing_silence = 0
                self.chunks_since_trigger = 1
                self.get_logger().info('Speech segment started')
        else:
            self.segment_buffer.append(chunk)
            self.chunks_since_trigger += 1
            if is_speech:
                self.trailing_silence = 0
            else:
                self.trailing_silence += 1
            if self.trailing_silence >= self.stop_chunks or \
               self.chunks_since_trigger >= self.max_chunks:
                self._close_segment()

    def _close_segment(self):
        if not self.segment_buffer:
            return
        segment_audio = np.concatenate(self.segment_buffer, dtype=np.float32)
        self.segment_buffer.clear()
        self.speech_active = False
        self.trailing_silence = 0
        self.chunks_since_trigger = 0
        self.pre_buffer.clear()

        self.turn_pub.publish(String(data=f'pending,{self._expected_s:.2f}'))
        threading.Thread(target=self._predict, args=(segment_audio,),
                         daemon=True).start()

    def _predict(self, segment_audio: np.ndarray):
        if self.robot_speaking:
            self.get_logger().info('skipping prediction; turn already committed')
            return
        dur_sec = segment_audio.size / self.sample_rate
        self.get_logger().info(f'Processing segment ({dur_sec:.2f}s)...')
        with self._infer_lock:
            try:
                result = self.predictor.predict(segment_audio)
            except Exception as exc:
                self.get_logger().error(f'prediction failed: {exc}')
                return
        prediction = "complete" if result["prediction"] == 1 else "incomplete"
        probability = result["probability"]
        self.get_logger().info(f'Turn prediction: {prediction} (prob={probability:.4f})')
        self.turn_pub.publish(String(data=f'{prediction},{probability:.4f}'))


def main(args=None):
    rclpy.init(args=args)
    node = TurnEndDetectorNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        node.get_logger().info('Shutdown request.')
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
