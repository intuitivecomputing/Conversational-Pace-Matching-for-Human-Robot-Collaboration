from __future__ import annotations

from dataclasses import dataclass, fields
from typing import Optional

import cv2
import numpy as np
import rclpy
import cv2 as _cv2
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from sensor_msgs.msg import CompressedImage


@dataclass
class CameraConfig:

    device_path: str = "/dev/video10"
    width: int = 640
    height: int = 480
    fps: int = 30
    fourcc: str = "YUYV"


class CameraStreamer(Node):

    def __init__(self) -> None:
        super().__init__("camera_streamer")

        defaults = CameraConfig()
        for field in fields(CameraConfig):
            default_value = getattr(defaults, field.name)
            self.declare_parameter(field.name, default_value)

        self._config = CameraConfig(
            **{
                field.name: self.get_parameter(field.name).value
                for field in fields(CameraConfig)
            }
        )

        self._cap: Optional[cv2.VideoCapture] = None

        try:
            self._cap = cv2.VideoCapture(self._config.device_path, cv2.CAP_V4L2)
            if not self._cap.isOpened():
                raise RuntimeError(f"Failed to open camera at {self._config.device_path}")

            self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, self._config.width)
            self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self._config.height)

            fourcc_int = cv2.VideoWriter_fourcc(*self._config.fourcc)
            self._cap.set(cv2.CAP_PROP_FOURCC, fourcc_int)

            self._cap.set(cv2.CAP_PROP_FPS, self._config.fps)

            self.get_logger().info(
                f"Camera initialized (device={self._config.device_path}, {self._config.width}x{self._config.height}@{self._config.fps}Hz, format={self._config.fourcc})"
            )
        except Exception as exc:
            self.get_logger().error(f"Failed to initialize camera: {exc}")
            raise

        self._publisher = self.create_publisher(
            CompressedImage, "camera/image_raw/compressed", 10)

        frame_period = 1.0 / max(self._config.fps, 1)
        self._timer = self.create_timer(frame_period, self._capture_and_publish)

    def _capture_and_publish(self) -> None:
        if self._cap is None:
            self.get_logger().error("Camera not initialized")
            return

        ok, frame = self._cap.read()
        if not ok:
            self.get_logger().error("Failed to capture frame")
            return

        try:
            ok2, buf = _cv2.imencode(".jpg", frame,
                                     [_cv2.IMWRITE_JPEG_QUALITY, 85])
            if not ok2:
                self.get_logger().error("JPEG encode failed")
                return
            msg = CompressedImage()
            msg.format = "jpeg"
            msg.data = buf.tobytes()
            self._publisher.publish(msg)
        except Exception as exc:
            self.get_logger().error(f"Failed to publish frame: {exc}")

    def destroy_node(self) -> bool:
        if self._cap is not None:
            self._cap.release()
        return super().destroy_node()


def main(args: Optional[list[str]] = None) -> None:
    rclpy.init(args=args)
    node = CameraStreamer()
    executor = MultiThreadedExecutor()
    executor.add_node(node)

    try:
        executor.spin()
    finally:
        executor.remove_node(node)
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
