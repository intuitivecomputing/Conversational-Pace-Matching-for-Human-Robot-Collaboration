from __future__ import annotations

import json
import os
import threading
import time
from typing import Any, Dict, List, Optional

import rclpy
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile
from std_msgs.msg import Float32, String

from pace_matching.pace_metrics import lexical_density, word_count
from pace_matching.pace_policy import PAPER_PARAMS, PacePolicy

CONDITIONS = ("pace_matching", "baseline")


class PaceAdapter(Node):
    def __init__(self) -> None:
        super().__init__("pace_adapter")
        self.declare_parameter("condition", "pace_matching")
        self._condition = str(self.get_parameter("condition").value)
        if self._condition not in CONDITIONS:
            raise ValueError(f"condition must be one of {CONDITIONS}")
        self._active = self._condition == "pace_matching"
        self._policy = PacePolicy()
        self._user: Dict[str, Any] = {}
        self._lock = threading.Lock()
        self._records: List[Dict[str, Any]] = []
        self._open: Optional[Dict[str, Any]] = None
        self._session_dir: Optional[str] = None

        latched = QoSProfile(depth=1)
        latched.durability = DurabilityPolicy.TRANSIENT_LOCAL
        self._rate_pub = self.create_publisher(Float32, "rate_target_wpm", latched)
        self._style_pub = self.create_publisher(String, "style_directive", latched)
        self._event_pub = self.create_publisher(String, "adaptation_event", 20)
        self.create_subscription(String, "user_state", self._on_user_state, 10)
        self.create_subscription(String, "conversation_event", self._on_convo, 20)
        self.create_subscription(String, "session_info", self._on_session, latched)

        if self._active:
            self._publish_targets()
        self.get_logger().info(f"pace_adapter up (condition={self._condition})")

    def _on_user_state(self, msg: String) -> None:
        try:
            state = json.loads(msg.data)
        except (json.JSONDecodeError, TypeError):
            return
        with self._lock:
            self._user = state
            changed = self._policy.update(state)
        if any(changed.values()):
            self._emit("targets_changed",
                       changed=[k for k, v in changed.items() if v],
                       user={k: state.get(k) for k in PAPER_PARAMS},
                       targets=self._policy.targets(),
                       applied=self._active)
            if self._active:
                self._publish_targets()

    def _publish_targets(self) -> None:
        t = self._policy.targets()
        self._rate_pub.publish(Float32(data=float(t["rate_wpm"])))
        self._style_pub.publish(String(data=json.dumps({
            "target_words": int(round(t["length_words"])),
            "density_target": round(float(t["density"]), 4)})))

    def _on_session(self, msg: String) -> None:
        try:
            self._session_dir = json.loads(msg.data).get("session_dir")
        except (json.JSONDecodeError, TypeError, AttributeError):
            return
        self._save()

    def _on_convo(self, msg: String) -> None:
        try:
            ev = json.loads(msg.data)
        except (json.JSONDecodeError, TypeError):
            return
        kind = ev.get("kind")
        if kind == "user_turn":
            with self._lock:
                if self._open is not None:
                    self._records.append(self._open)
                self._open = {
                    "time": time.time(),
                    "trigger_user_utterance": str(ev.get("text", "")),
                    "user_state": {k: self._user.get(k) for k in
                                   ("rate_wpm", "length_words", "density",
                                    "n_utts", "speech_s")},
                    "targets": self._policy.targets(),
                    "applied": self._active,
                }
            self._save()
        elif kind == "robot_turn":
            text = str(ev.get("text", ""))
            with self._lock:
                if self._open is not None:
                    self._open["delivered_robot_utterance"] = text
                    self._open["delivered_measured"] = {
                        "length_words": word_count(text),
                        "density": lexical_density(text)}
            self._save()

    def _save(self) -> None:
        if not self._session_dir:
            return
        with self._lock:
            records = self._records + ([self._open] if self._open else [])
        doc = {"condition": self._condition,
               "params": {k: vars(v) for k, v in PAPER_PARAMS.items()},
               "decisions": records}
        path = os.path.join(self._session_dir, "control_trace.json")
        try:
            with open(path + ".tmp", "w") as f:
                json.dump(doc, f, indent=1, ensure_ascii=False)
            os.replace(path + ".tmp", path)
        except OSError as exc:
            self.get_logger().warn(f"control trace write failed: {exc}")

    def _emit(self, kind: str, **fields) -> None:
        payload = {"kind": kind, "time": time.time()}
        payload.update(fields)
        self._event_pub.publish(String(data=json.dumps(payload)))


def main(args: Optional[list] = None) -> None:
    rclpy.init(args=args)
    node = PaceAdapter()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
