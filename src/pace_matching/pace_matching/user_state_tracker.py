from __future__ import annotations

import json
import threading
import time
from typing import List, Optional, Tuple

import rclpy
from rclpy.node import Node
from std_msgs.msg import String

from pace_matching.pace_metrics import (OneMinuteWindow, Utterance,
                                         is_substantive, lexical_density,
                                         word_count)


class UserStateTracker(Node):
    def __init__(self) -> None:
        super().__init__("user_state_tracker")
        self.declare_parameter("window_s", 60.0)
        self.declare_parameter("publish_period_s", 1.0)
        self._window = OneMinuteWindow(
            float(self.get_parameter("window_s").value))
        self._lock = threading.Lock()
        self._timed_active = False
        self._last: Optional[Tuple[float, str, Optional[Utterance]]] = None

        self.create_subscription(String, "asr_timed", self._on_timed, 20)
        self.create_subscription(String, "asr_text", self._on_final, 20)
        self._pub = self.create_publisher(String, "user_state", 10)
        self._event_pub = self.create_publisher(String, "adaptation_event", 20)
        self.create_timer(float(self.get_parameter("publish_period_s").value),
                          self._publish)
        self.get_logger().info(
            f"user_state_tracker up (window {self._window.window_s:.0f} s)")

    def _on_timed(self, msg: String) -> None:
        try:
            d = json.loads(msg.data)
            text = str(d.get("text", "")).strip()
            words = [(str(w), float(s), float(e)) for w, s, e in d["words"]]
        except (json.JSONDecodeError, TypeError, ValueError, KeyError):
            return
        self._timed_active = True
        if text:
            self._ingest(text, words)

    def _on_final(self, msg: String) -> None:
        if self._timed_active:
            return
        text = (msg.data or "").strip()
        if text.startswith("{"):
            try:
                text = str(json.loads(text).get("text", "")).strip()
            except (json.JSONDecodeError, TypeError):
                pass
        if text:
            self._ingest(text, None)

    def _ingest(self, text: str,
                timed: Optional[List[Tuple[str, float, float]]]) -> None:
        now = time.time()
        speech_s = None
        if timed:
            speech_s = max(0.0, timed[-1][2] - timed[0][1])
        if self._last is not None and now - self._last[0] <= 2.0 and \
                self._last[1].endswith(text.lower()):
            prev = self._last[2]
            if speech_s is not None and prev is not None and \
                    prev.speech_s is None and self._last[1] == text.lower():
                with self._lock:
                    prev.speech_s = speech_s
                self._emit("utterance_timed", text=text,
                           speech_s=round(speech_s, 3))
                self._publish()
            return
        self._last = (now, text.lower(), None)
        if not is_substantive(text):
            self._emit("utterance_excluded", text=text)
            return
        utt = Utterance(t_end=now, text=text, words=word_count(text),
                        density=lexical_density(text), speech_s=speech_s)
        with self._lock:
            self._window.add(utt)
        self._last = (now, text.lower(), utt)
        self._emit("utterance_measured", text=text, words=utt.words,
                   density=None if utt.density is None else round(utt.density, 4),
                   speech_s=None if speech_s is None else round(speech_s, 3))
        self._publish()

    def _emit(self, kind: str, **fields) -> None:
        payload = {"kind": kind, "time": time.time()}
        payload.update(fields)
        self._event_pub.publish(String(data=json.dumps(payload)))

    def _publish(self) -> None:
        now = time.time()
        with self._lock:
            est = self._window.estimate(now)
        est["window_s"] = self._window.window_s
        est["t"] = now
        self._pub.publish(String(data=json.dumps(est)))


def main(args: Optional[list] = None) -> None:
    rclpy.init(args=args)
    node = UserStateTracker()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
