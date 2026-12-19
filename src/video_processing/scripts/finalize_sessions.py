#!/usr/bin/env python3
import glob
import os
import subprocess
import sys

DEFAULT_ROOTS = ["/root/m_ws/log/pace_matching_traces",
                 "/root/m_ws/log/conversation_runtime_traces"]


def mux(folder: str) -> str:
    avis = sorted(glob.glob(os.path.join(folder, "raw_video_*.avi")))
    wavs = sorted(glob.glob(os.path.join(folder, "raw_audio_*.wav")))
    out = os.path.join(folder, "session.mkv")
    if os.path.exists(out):
        return "done"
    if not avis or not wavs:
        return "incomplete"
    tmp = out + ".tmp.mkv"
    r = subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error",
         "-i", avis[0], "-i", wavs[0],
         "-c:v", "copy", "-c:a", "aac", "-b:a", "96k", "-shortest", tmp],
        capture_output=True, text=True)
    if r.returncode != 0 or not os.path.exists(tmp):
        sys.stderr.write(f"{folder}: ffmpeg failed: {r.stderr[-200:]}\n")
        return "failed"
    os.replace(tmp, out)
    return "muxed"


def main() -> int:
    roots = sys.argv[1:] or DEFAULT_ROOTS
    counts = {}
    for root in roots:
        for folder in sorted(glob.glob(os.path.join(root, "*/"))):
            state = mux(folder.rstrip("/"))
            counts[state] = counts.get(state, 0) + 1
            if state == "muxed":
                print(f"muxed: {folder}")
    print(f"finalize_sessions: {counts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
