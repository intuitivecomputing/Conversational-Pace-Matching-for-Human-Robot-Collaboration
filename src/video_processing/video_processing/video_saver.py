#!/usr/bin/env python3
from __future__ import annotations

import csv
import json
import os
import threading
import time
import wave
from dataclasses import dataclass, fields
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, TextIO

import cv2
import numpy as np
import rclpy

from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from sensor_msgs.msg import CompressedImage
from std_msgs.msg import Float32MultiArray, String
from std_srvs.srv import SetBool

from .raw_bundle import (
    atomic_write_json,
    fsync_directory,
    fsync_path,
    validate_raw_bundle,
)


@dataclass
class VideoSaverConfig:

    output_directory: str = "/root/data/recordings"
    video_fps: int = 30
    audio_rate: int = 16000
    flush_interval_frames: int = 300


class VideoSaver(Node):

    def __init__(self) -> None:
        super().__init__("video_saver")

        defaults = VideoSaverConfig()
        for field in fields(VideoSaverConfig):
            self.declare_parameter(field.name, getattr(defaults, field.name))
        self._config = VideoSaverConfig(
            **{
                field.name: self.get_parameter(field.name).value
                for field in fields(VideoSaverConfig)
            }
        )

        self._output_dir = Path(self._config.output_directory).resolve()
        self._output_dir.mkdir(parents=True, exist_ok=True)

        from rcl_interfaces.msg import SetParametersResult

        def _on_params(params):
            for pr in params:
                if pr.name == "output_directory" and not self.recording:
                    self._output_dir = Path(str(pr.value)).resolve()
                    self._output_dir.mkdir(parents=True, exist_ok=True)
                    self.get_logger().info(f"output directory -> {self._output_dir}")
            return SetParametersResult(successful=True)

        self.add_on_set_parameters_callback(_on_params)

        self.start_service = self.create_service(
            SetBool, "start_recording", self.start_recording_callback
        )
        self.stop_service = self.create_service(
            SetBool, "stop_recording", self.stop_recording_callback
        )
        self._recording_complete_pub = self.create_publisher(
            String, "recording_complete", 10
        )
        self.image_sub = self.create_subscription(
            CompressedImage, "camera/image_raw/compressed",
            self.image_callback, 10
        )
        self.audio_sub = self.create_subscription(
            Float32MultiArray, "mic_audio", self.audio_callback, 30
        )

        self.recording = False
        self._finalizing = False
        self._write_lock = threading.Lock()

        self._recording_start_time = 0.0
        self._recording_started_at = ""
        self._first_video_timestamp: Optional[float] = None
        self._first_audio_timestamp: Optional[float] = None
        self._raw_video_writer: Optional[cv2.VideoWriter] = None
        self._fps_probe: list = []
        self._measured_fps: float = 0.0
        self._timestamp_file: Optional[TextIO] = None
        self._timestamp_writer: Optional[csv.writer] = None
        self._audio_file: Optional[wave.Wave_write] = None
        self._frame_size: Optional[tuple[int, int]] = None

        self._session_token = ""
        self._video_path = Path()
        self._audio_path = Path()
        self._timestamps_path = Path()
        self._manifest_path = Path()
        self._last_result: Optional[dict[str, Any]] = None

        self._frames_written = 0
        self._audio_samples_written = 0
        self._audio_chunks_written = 0
        self._frame_drops = 0
        self._audio_errors = 0

        recovered = self._recover_stranded_bundles()
        self.get_logger().info(
            "Video saver initialized for durable raw bundles "
            f"(flush every {self._config.flush_interval_frames} frames, "
            f"recovered manifests={recovered})"
        )

    def start_recording_callback(
        self, request: SetBool.Request, response: SetBool.Response
    ) -> SetBool.Response:
        if not request.data:
            response.success = False
            response.message = "Use data=True to start recording"
            return response
        if self.recording or self._finalizing:
            response.success = False
            response.message = "Recording or finalization already active"
            return response

        now = datetime.now(timezone.utc)
        self._fps_probe.clear()
        self._measured_fps = 0.0
        self._session_token = now.strftime("%Y-%m-%d_%H-%M-%S")
        self._video_path = self._output_dir / f"raw_video_{self._session_token}.avi"
        self._audio_path = self._output_dir / f"raw_audio_{self._session_token}.wav"
        self._timestamps_path = (
            self._output_dir / f"video_timestamps_{self._session_token}.csv"
        )
        self._manifest_path = (
            self._output_dir / f"sync_manifest_{self._session_token}.json"
        )

        self._frames_written = 0
        self._audio_samples_written = 0
        self._audio_chunks_written = 0
        self._frame_drops = 0
        self._audio_errors = 0
        self._frame_size = None
        self._first_video_timestamp = None
        self._first_audio_timestamp = None
        self._raw_video_writer = None
        self._last_result = None
        self._recording_start_time = time.monotonic()
        self._recording_started_at = now.isoformat()

        try:
            self._timestamp_file = self._timestamps_path.open(
                "w", encoding="utf-8", newline=""
            )
            self._timestamp_writer = csv.writer(self._timestamp_file)
            self._timestamp_writer.writerow(
                ["frame_index", "monotonic_offset_sec"]
            )
            self._timestamp_file.flush()

            self._audio_file = wave.open(str(self._audio_path), "wb")
            self._audio_file.setnchannels(1)
            self._audio_file.setsampwidth(2)
            self._audio_file.setframerate(self._config.audio_rate)
        except Exception as exc:
            try:
                self._close_outputs()
            except Exception as close_exc:
                self.get_logger().error(
                    f"Initialization cleanup also failed: {close_exc}"
                )
            response.success = False
            response.message = f"Failed to initialize raw recording: {exc}"
            self.get_logger().error(response.message)
            return response

        self.recording = True
        response.success = True
        response.message = json.dumps(
            {"status": "recording", "session_id": self._session_token}
        )
        self.get_logger().info(f"Raw recording started: {self._session_token}")
        return response

    def stop_recording_callback(
        self, request: SetBool.Request, response: SetBool.Response
    ) -> SetBool.Response:
        if self._last_result is not None and not self.recording:
            response.success = bool(self._last_result.get("recoverable"))
            response.message = json.dumps(self._last_result)
            return response
        if not self.recording:
            response.success = False
            response.message = json.dumps(
                {"status": "failed", "recoverable": False, "error": "Not recording"}
            )
            return response

        result = self._finalize_recording("session_end")
        response.success = bool(result.get("recoverable"))
        response.message = json.dumps(result)
        return response

    def image_callback(self, msg: Image) -> None:
        if not self.recording:
            return
        frame_time = time.monotonic()
        try:
            cv_image = cv2.imdecode(
                np.frombuffer(bytes(msg.data), dtype=np.uint8), cv2.IMREAD_COLOR)
            if cv_image is None:
                raise ValueError("JPEG decode failed")
        except Exception as exc:
            self.get_logger().error(f"Error converting image: {exc}")
            self._frame_drops += 1
            return

        with self._write_lock:
            if not self.recording:
                return
            try:
                relative_time = frame_time - self._recording_start_time
                if self._first_video_timestamp is None:
                    self._first_video_timestamp = relative_time

                if self._raw_video_writer is None:
                    self._fps_probe.append((relative_time, cv_image))
                    if len(self._fps_probe) < 15:
                        return
                    times = [ts for ts, _ in self._fps_probe]
                    spans = [b - a for a, b in zip(times, times[1:])]
                    spans.sort()
                    measured = 1.0 / max(spans[len(spans) // 2], 1e-3)
                    fps = round(min(measured, float(self._config.video_fps)), 1)
                    height, width = cv_image.shape[:2]
                    self._frame_size = (width, height)
                    fourcc = cv2.VideoWriter_fourcc(*"MJPG")
                    self._raw_video_writer = cv2.VideoWriter(
                        str(self._video_path), fourcc, fps, (width, height),
                    )
                    if not self._raw_video_writer.isOpened():
                        self._raw_video_writer = None
                        raise RuntimeError("Failed to open raw AVI writer")
                    self._measured_fps = fps
                    self.get_logger().info(
                        f"AVI opened at measured {fps} fps")
                    for _, buffered in self._fps_probe[:-1]:
                        self._raw_video_writer.write(buffered)
                    self._fps_probe.clear()

                self._raw_video_writer.write(cv_image)
                if self._timestamp_writer is None:
                    raise RuntimeError("Timestamp writer is unavailable")
                self._timestamp_writer.writerow(
                    [self._frames_written, f"{relative_time:.9f}"]
                )
                self._frames_written += 1

                if (
                    self._frames_written
                    % max(self._config.flush_interval_frames, 1)
                    == 0
                ):
                    self._flush_open_metadata()
            except Exception as exc:
                self._frame_drops += 1
                self.get_logger().error(f"Error writing video frame: {exc}")

    def audio_callback(self, msg: Float32MultiArray) -> None:
        if not self.recording or self._audio_file is None:
            return
        audio_time = time.monotonic()
        try:
            audio_data = np.asarray(msg.data, dtype=np.float32)
            audio_data = np.clip(audio_data, -1.0, 1.0)
            audio_int16 = (audio_data * 32767).astype(np.int16)
            with self._write_lock:
                if not self.recording or self._audio_file is None:
                    return
                relative_time = audio_time - self._recording_start_time
                if self._first_audio_timestamp is None:
                    self._first_audio_timestamp = relative_time
                self._audio_file.writeframes(audio_int16.tobytes())
                self._audio_samples_written += len(audio_int16)
                self._audio_chunks_written += 1
                if self._audio_chunks_written % 100 == 0:
                    self._flush_open_metadata()
        except Exception as exc:
            self._audio_errors += 1
            self.get_logger().error(f"Error writing audio: {exc}")

    def _write_manifest_early(self, ended_at, duration: float) -> None:
        atomic_write_json(self._manifest_path, {
            "session_id": self._session_token,
            "recording_started_at": self._recording_started_at,
            "recording_ended_at": ended_at.isoformat(),
            "recording_duration_sec": round(duration, 3),
            "measured_fps": self._measured_fps,
            "provisional": True,
        })

    def _finalize_recording(self, reason: str) -> dict[str, Any]:
        self.recording = False
        self._finalizing = True
        ended_at = datetime.now(timezone.utc)
        duration = max(0.0, time.monotonic() - self._recording_start_time)
        close_errors: list[str] = []

        with self._write_lock:
            try:
                self._close_outputs()
            except Exception as exc:
                close_errors.append(f"Failed to close recording outputs: {exc}")

        try:
            self._write_manifest_early(ended_at, duration)
        except Exception as exc:
            close_errors.append(f"early manifest failed: {exc}")

        for path in (self._video_path, self._audio_path, self._timestamps_path):
            try:
                if path.is_file():
                    fsync_path(path)
            except OSError as exc:
                close_errors.append(f"Failed to fsync {path}: {exc}")

        validation = validate_raw_bundle(
            self._video_path,
            self._audio_path,
            self._timestamps_path,
        )
        validation["errors"] = close_errors + validation["errors"]
        recoverable = not validation["errors"]
        status = "raw_ready" if recoverable else "incomplete"

        manifest = self._build_manifest(
            status=status,
            recoverable=recoverable,
            reason=reason,
            ended_at=ended_at,
            duration=duration,
            validation=validation,
        )
        try:
            atomic_write_json(self._manifest_path, manifest)
        except Exception as exc:
            manifest["status"] = "failed"
            manifest["recoverable"] = False
            manifest["validation"]["errors"].append(
                f"Failed to write durable manifest: {exc}"
            )

        result = {
            "status": manifest["status"],
            "recoverable": manifest["recoverable"],
            "session_id": self._session_token,
            "manifest_path": str(self._manifest_path),
            "warnings": manifest["validation"]["warnings"],
            "errors": manifest["validation"]["errors"],
        }
        self._last_result = result
        self._finalizing = False
        self._recording_complete_pub.publish(String(data=json.dumps(result)))

        log = self.get_logger().info if result["recoverable"] else self.get_logger().error
        log(
            f"Raw recording finalized: status={result['status']}, "
            f"manifest={result['manifest_path']}"
        )
        return result

    def _build_manifest(
        self,
        *,
        status: str,
        recoverable: bool,
        reason: str,
        ended_at: datetime,
        duration: float,
        validation: dict[str, Any],
    ) -> dict[str, Any]:
        width, height = self._frame_size or (0, 0)
        return {
            "schema_version": 1,
            "status": status,
            "recoverable": recoverable,
            "session_id": self._session_token,
            "stop_reason": reason,
            "recording_started_at": self._recording_started_at,
            "recording_ended_at": ended_at.isoformat(),
            "recording_duration_sec": round(duration, 6),
            "clock": {
                "timestamp_basis": "seconds from shared monotonic recording start",
                "first_video_offset_sec": self._first_video_timestamp,
                "first_audio_offset_sec": self._first_audio_timestamp,
            },
            "video": {
                "path": str(self._video_path),
                "codec": "MJPG",
                "container": "AVI",
                "nominal_fps": self._config.video_fps,
                "measured_fps": self._measured_fps,
                "width": width,
                "height": height,
                "frames_written": self._frames_written,
                "frame_drops": self._frame_drops,
                "timestamps_path": str(self._timestamps_path),
            },
            "audio": {
                "path": str(self._audio_path),
                "format": "PCM_S16LE",
                "sample_rate_hz": self._config.audio_rate,
                "channels": 1,
                "samples_written": self._audio_samples_written,
                "write_errors": self._audio_errors,
            },
            "validation": validation,
        }

    def _flush_open_metadata(self) -> None:
        if self._timestamp_file is not None:
            self._timestamp_file.flush()
            os.fsync(self._timestamp_file.fileno())
        if self._audio_file is not None:
            audio_stream = getattr(self._audio_file, "_file", None)
            if audio_stream is not None:
                audio_stream.flush()
                os.fsync(audio_stream.fileno())

    def _close_outputs(self) -> None:
        errors: list[str] = []
        if self._raw_video_writer is not None:
            try:
                self._raw_video_writer.release()
            except Exception as exc:
                errors.append(f"video close failed: {exc}")
            finally:
                self._raw_video_writer = None
        if self._timestamp_file is not None:
            try:
                self._timestamp_file.flush()
                os.fsync(self._timestamp_file.fileno())
            except Exception as exc:
                errors.append(f"timestamp flush failed: {exc}")
            try:
                self._timestamp_file.close()
            except Exception as exc:
                errors.append(f"timestamp close failed: {exc}")
            finally:
                self._timestamp_file = None
                self._timestamp_writer = None
        if self._audio_file is not None:
            try:
                self._audio_file.close()
            except Exception as exc:
                errors.append(f"audio close failed: {exc}")
            finally:
                self._audio_file = None
        if errors:
            raise RuntimeError("; ".join(errors))

    def _recover_stranded_bundles(self) -> int:
        recovered = 0
        for video_path in self._output_dir.glob("raw_video_*.avi"):
            token = video_path.stem.removeprefix("raw_video_")
            manifest_path = self._output_dir / f"sync_manifest_{token}.json"
            if manifest_path.exists():
                continue
            audio_candidates = [
                self._output_dir / f"raw_audio_{token}.wav",
                self._output_dir / f"temp_audio_{token}.wav",
            ]
            timestamp_candidates = [
                self._output_dir / f"video_timestamps_{token}.csv",
                self._output_dir / f"timestamps_{token}.txt",
            ]
            audio_path = next((path for path in audio_candidates if path.exists()), None)
            timestamps_path = next(
                (path for path in timestamp_candidates if path.exists()), None
            )
            if audio_path is None or timestamps_path is None:
                continue

            if timestamps_path.suffix == ".txt":
                timestamps_path = self._convert_legacy_timestamps(
                    token, timestamps_path
                )
            validation = validate_raw_bundle(
                video_path, audio_path, timestamps_path
            )
            validation["warnings"].append(
                "Legacy recovery cannot reconstruct the original first-audio "
                "monotonic offset; offline sync may need manual adjustment"
            )
            payload = {
                "schema_version": 1,
                "status": (
                    "raw_ready" if validation["recoverable"] else "incomplete"
                ),
                "recoverable": validation["recoverable"],
                "session_id": token,
                "stop_reason": "startup_recovery",
                "recording_started_at": "",
                "recording_ended_at": "",
                "recording_duration_sec": None,
                "clock": {
                    "timestamp_basis": (
                        "seconds from shared monotonic recording start"
                    ),
                    "first_video_offset_sec": None,
                    "first_audio_offset_sec": None,
                },
                "video": {
                    "path": str(video_path),
                    "codec": "MJPG",
                    "container": "AVI",
                    "nominal_fps": self._config.video_fps,
                "measured_fps": self._measured_fps,
                    "timestamps_path": str(timestamps_path),
                },
                "audio": {
                    "path": str(audio_path),
                    "format": "PCM_S16LE",
                    "sample_rate_hz": self._config.audio_rate,
                    "channels": 1,
                },
                "validation": validation,
            }
            try:
                atomic_write_json(manifest_path, payload)
                recovered += 1
            except OSError as exc:
                self.get_logger().warning(
                    f"Could not write recovery manifest for {token}: {exc}"
                )
        return recovered

    def _convert_legacy_timestamps(self, token: str, source: Path) -> Path:
        destination = self._output_dir / f"video_timestamps_{token}.csv"
        if destination.exists():
            return destination
        temporary = destination.with_suffix(".csv.partial")
        with source.open("r", encoding="utf-8") as source_handle:
            with temporary.open("w", encoding="utf-8", newline="") as output:
                writer = csv.writer(output)
                writer.writerow(["frame_index", "monotonic_offset_sec"])
                for index, line in enumerate(source_handle):
                    value = line.strip()
                    if value:
                        writer.writerow([index, value])
                output.flush()
                os.fsync(output.fileno())
        os.replace(temporary, destination)
        fsync_directory(destination.parent)
        return destination

    def destroy_node(self) -> None:
        if self.recording:
            try:
                self._finalize_recording("node_shutdown")
            except Exception as exc:
                self.get_logger().error(
                    f"Emergency recording finalization failed: {exc}"
                )
        else:
            try:
                with self._write_lock:
                    self._close_outputs()
            except Exception as exc:
                self.get_logger().error(f"Recording cleanup failed: {exc}")
        super().destroy_node()


def main(args: Optional[list[str]] = None) -> None:
    rclpy.init(args=args)
    node = VideoSaver()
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
