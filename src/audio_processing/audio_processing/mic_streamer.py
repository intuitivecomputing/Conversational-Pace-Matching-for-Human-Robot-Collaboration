#!/usr/bin/env python3
from typing import Optional

import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.client import Client
import sounddevice as sd

from std_msgs.msg import Float32MultiArray
from m_interfaces.srv import ControlLED


class MicStreamer(Node):

    def __init__(self):
        super().__init__('mic_streamer')
        self.publisher_ = self.create_publisher(
            Float32MultiArray, 'mic_audio', 30)
        self.rate = 16000
        self.chunk = 1024

        self.led_client: Optional[Client] = self.create_client(
            ControlLED, 'control_led'
        )

        self.get_logger().info('Starting microphone stream...')
        self.stream = sd.InputStream(
            samplerate=self.rate,
            channels=2,
            blocksize=self.chunk,
            callback=self.audio_callback
        )
        self.stream.start()

        self._turn_led_on()

    def _turn_led_on(self) -> None:
        if not self.led_client.wait_for_service(timeout_sec=2.0):
            self.get_logger().warn(
                'LED control service not available - continuing without LED'
            )
            return

        request = ControlLED.Request()
        request.enabled = True
        future = self.led_client.call_async(request)
        future.add_done_callback(self._led_response_callback)

    def _led_response_callback(self, future) -> None:
        try:
            response = future.result()
            if response.success:
                self.get_logger().info('LED turned on successfully')
            else:
                self.get_logger().warn(f'LED control failed: {response.message}')
        except Exception as e:
            self.get_logger().warn(f'Failed to turn on LED: {e}')

    def audio_callback(self, indata, frames, time, status):
        if status:
            self.get_logger().warn(f"Stream status: {status}")
        audio_msg = Float32MultiArray()
        audio_msg.data = indata[:, 0].tolist()
        self.publisher_.publish(audio_msg)

    def destroy_node(self):
        self.stream.stop()
        self.stream.close()
        self._turn_led_off()
        super().destroy_node()

    def _turn_led_off(self) -> None:
        if not self.led_client.wait_for_service(timeout_sec=1.0):
            return

        request = ControlLED.Request()
        request.enabled = False
        future = self.led_client.call_async(request)


def main(args=None):
    rclpy.init(args=args)
    node = MicStreamer()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        node.get_logger().info('Shutdown request (Ctrl-C).')
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()