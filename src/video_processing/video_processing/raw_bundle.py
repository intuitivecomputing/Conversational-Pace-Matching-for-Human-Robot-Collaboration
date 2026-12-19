from __future__ import annotations

import csv
import json
import os
import wave
from pathlib import Path
from typing import Any

import cv2


def fsync_path(path: Path) -> None:
    with path.open("rb") as handle:
        os.fsync(handle.fileno())


def fsync_directory(path: Path) -> None:
    try:
        descriptor = os.open(path, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    temporary = path.with_suffix(path.suffix + ".partial")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)
    fsync_directory(path.parent)


def validate_raw_bundle(
    video_path: Path,
    audio_path: Path,
    timestamps_path: Path,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    video_frames = 0
    timestamp_count = 0
    audio_samples = 0
    audio_rate = 0

    if not video_path.is_file() or video_path.stat().st_size == 0:
        errors.append(f"Video file is missing or empty: {video_path}")
    else:
        capture = cv2.VideoCapture(str(video_path))
        try:
            if not capture.isOpened():
                errors.append(f"Video file is not readable: {video_path}")
            else:
                video_frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
                readable, _ = capture.read()
                if not readable:
                    errors.append(f"Video contains no readable frames: {video_path}")
        finally:
            capture.release()

    if not audio_path.is_file() or audio_path.stat().st_size <= 44:
        errors.append(f"Audio file is missing or empty: {audio_path}")
    else:
        try:
            with wave.open(str(audio_path), "rb") as audio:
                audio_samples = audio.getnframes()
                audio_rate = audio.getframerate()
                if audio_samples <= 0:
                    errors.append(f"Audio contains no samples: {audio_path}")
        except (OSError, EOFError, wave.Error) as exc:
            errors.append(f"Audio file is not readable: {exc}")

    if not timestamps_path.is_file() or timestamps_path.stat().st_size == 0:
        errors.append(f"Timestamp file is missing or empty: {timestamps_path}")
    else:
        try:
            with timestamps_path.open("r", encoding="utf-8", newline="") as handle:
                reader = csv.DictReader(handle)
                previous = -1.0
                for row in reader:
                    timestamp = float(row["monotonic_offset_sec"])
                    if timestamp < previous:
                        errors.append("Video timestamps are not monotonic")
                        break
                    previous = timestamp
                    timestamp_count += 1
        except (KeyError, TypeError, ValueError, OSError) as exc:
            errors.append(f"Timestamp file is not readable: {exc}")

    if video_frames and timestamp_count and video_frames != timestamp_count:
        warnings.append(
            f"Video frame count ({video_frames}) differs from timestamp count "
            f"({timestamp_count})"
        )

    return {
        "recoverable": not errors,
        "errors": errors,
        "warnings": warnings,
        "observed": {
            "video_frames": video_frames,
            "timestamp_count": timestamp_count,
            "audio_samples": audio_samples,
            "audio_rate_hz": audio_rate,
        },
    }
