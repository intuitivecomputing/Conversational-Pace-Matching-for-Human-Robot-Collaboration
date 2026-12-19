#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

import rclpy
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile
from std_msgs.msg import Bool, Float32, String
from std_srvs.srv import SetBool, Trigger
from rcl_interfaces.srv import SetParameters
from rcl_interfaces.msg import Parameter, ParameterValue, ParameterType
from m_interfaces.srv import ExecutePrimitive

from conversation_runtime.cost import CostAccumulator
from conversation_runtime.trace_logger import TraceLogger
from conversation_runtime.verdict import is_own_voice

from pace_matching.credentials import DEFAULT_OPENAI_KEY_FILE, load_openai_key
from pace_matching.pace_policy import tts_multiplier
from pace_matching.overlap import strip_overlap
from pace_matching.response_generator import ResponseGenerator, vary_expression
from pace_matching.syllables import count_speech_units
from pace_matching.tasks import INTROS, TASKS, task_label


class DialogManager(Node):
    def __init__(self) -> None:
        super().__init__("dialog_manager")

        self.declare_parameter("api_key_file", DEFAULT_OPENAI_KEY_FILE)
        self.declare_parameter("response_model", "gpt-5.4-mini")
        self.declare_parameter("condition", "pace_matching")
        self.declare_parameter("trace_dir", "/root/m_ws/log/pace_matching_traces")
        self.declare_parameter("turn_silence_s", 0.7)
        self.declare_parameter("hint_fast_commit_s", 0.35)
        self.declare_parameter("incomplete_extend_s", 1.5)
        self.declare_parameter("verdict_hold_budget_s", 0.9)
        self.declare_parameter("min_user_chars", 2)
        self.declare_parameter("allow_human_barge_in", True)
        self.declare_parameter("reject_echo_turns", True)
        self.declare_parameter("echo_window_s", 2.5)
        self.declare_parameter("false_commit_recover_s", 2.5)
        self.declare_parameter("reply_language", "en")
        self.declare_parameter("task_name", "")
        self.declare_parameter("thinking_behavior", True)
        self.declare_parameter("record_video", True)
        self.declare_parameter("gesture_behavior", True)
        self.declare_parameter("vad_topic", "vad_raw")
        self.declare_parameter("echo_ngram_filter", True)

        self._condition = str(self.get_parameter("condition").value)
        self._turn_silence = float(self.get_parameter("turn_silence_s").value)
        self._fast_commit = float(self.get_parameter("hint_fast_commit_s").value)
        self._incomplete_extend = float(self.get_parameter("incomplete_extend_s").value)
        self._hold_budget = float(self.get_parameter("verdict_hold_budget_s").value)
        self._min_chars = int(self.get_parameter("min_user_chars").value)
        self._allow_barge = bool(self.get_parameter("allow_human_barge_in").value)
        self._reject_echo = bool(self.get_parameter("reject_echo_turns").value)
        self._echo_window = float(self.get_parameter("echo_window_s").value)
        self._recover_s = float(self.get_parameter("false_commit_recover_s").value)
        self._thinking_behavior = bool(self.get_parameter("thinking_behavior").value)
        self._gesture_behavior = bool(self.get_parameter("gesture_behavior").value)
        self._vad_topic = str(self.get_parameter("vad_topic").value)
        self._echo_ngram = bool(self.get_parameter("echo_ngram_filter").value)
        self.declare_parameter("reply_temperature", 0.7)
        self.declare_parameter("voice_sps_1x", 4.7)
        self.declare_parameter("voice_sps_ema_alpha", 0.3)
        self.declare_parameter("rate_mult_min", 0.25)
        self.declare_parameter("rate_mult_max", 4.0)
        self._voice_sps = float(self.get_parameter("voice_sps_1x").value)
        self._sps_alpha = float(self.get_parameter("voice_sps_ema_alpha").value)
        self._mult_lo = float(self.get_parameter("rate_mult_min").value)
        self._mult_hi = float(self.get_parameter("rate_mult_max").value)
        self._rate_target_wpm: Optional[float] = None
        self._pending_cal: Optional[dict] = None
        self.declare_parameter("floor_check_s", 0.3)
        self._floor_check_s = float(self.get_parameter("floor_check_s").value)
        self._last_commit_kind: Optional[str] = None
        self.declare_parameter("late_final_grace_s", 1.5)
        self._late_final_grace = float(self.get_parameter("late_final_grace_s").value)
        self.declare_parameter("conversation_clock", True)
        self._convo_clock = bool(self.get_parameter("conversation_clock").value)
        self._convo_t0: Optional[float] = None
        if self._convo_clock:
            self.create_timer(5.0, self._update_clock)
        self._last_expr = ""
        self._expr_repeats = 0

        task_name = str(self.get_parameter("task_name").value).strip()
        if task_name and task_name not in TASKS:
            raise ValueError(
                f"unknown task_name {task_name!r}; known: {sorted(TASKS)}")

        self._gen = ResponseGenerator(
            self._load_api_key(),
            model=str(self.get_parameter("response_model").value),
            language=str(self.get_parameter("reply_language").value),
            task_context=TASKS.get(task_name, ""))
        self._gen.temperature = float(
            self.get_parameter("reply_temperature").value)

        threading.Thread(
            target=lambda: self.get_logger().info(
                f"reply model warm ({self._gen.warm_up():.1f}s)"),
            daemon=True).start()

        self._history: List[Tuple[str, str]] = []
        self._intro_done = False
        self._pending_user = ""
        import concurrent.futures as cf
        self._spec_pool = cf.ThreadPoolExecutor(max_workers=2)
        self._spec_text: Optional[str] = None
        self._spec_adaptive: Optional[Dict] = None
        self._spec_future = None
        self._ctx_epoch = 0
        self._spec_ctx_epoch = 0
        self._vad = False
        self._last_speech_at = 0.0
        self._turn_hint: Optional[str] = None
        self._robot_speaking = False
        self._robot_silent_at = 0.0
        self._barged_this_utterance = False
        self._synth_active = False
        self._thinking = False
        self._lock = threading.Lock()
        self._tts_seconds_seen = 0.0
        self._stats = {"turns": 0, "echo_rejected": 0, "human_barge_ins": 0,
                       "false_commits_recovered": 0, "user_continuations": 0,
                       "replies_regretted": 0}
        self._last_commit: Optional[Tuple[str, str, float]] = None

        self._cost = CostAccumulator()
        self._trace = TraceLogger(
            str(self.get_parameter("trace_dir").value),
            prefix="pace_matching",
            cost=self._cost,
            condition=dict(
                condition=self._condition,
                task=task_name or "base",
                task_name=task_label(task_name),
                response_model=str(self.get_parameter("response_model").value)))

        if bool(self.get_parameter("record_video").value):
            threading.Thread(target=self._start_video, daemon=True).start()

        cb = ReentrantCallbackGroup()
        self.create_subscription(String, "asr_text", self._on_asr_final, 20, callback_group=cb)
        self.create_subscription(Bool, self._vad_topic, self._on_vad, 20, callback_group=cb)
        self.create_subscription(String, "task_ui_context", self._on_ui_context,
                                 10, callback_group=cb)
        self.create_subscription(String, "ui_event", self._on_ui_event,
                                 20, callback_group=cb)
        gate_qos = QoSProfile(depth=1)
        gate_qos.durability = DurabilityPolicy.TRANSIENT_LOCAL
        self._task_gate: Optional[bool] = None
        self.create_subscription(Bool, "task_active", self._on_task_active,
                                 gate_qos, callback_group=cb)
        style_qos = QoSProfile(depth=1)
        style_qos.durability = DurabilityPolicy.TRANSIENT_LOCAL
        self.create_subscription(String, "style_directive", self._on_style,
                                 style_qos, callback_group=cb)
        self.create_subscription(Float32, "rate_target_wpm",
                                 self._on_rate_wpm, style_qos, callback_group=cb)
        self.create_subscription(String, "adaptation_event", self._on_ui_event,
                                 20, callback_group=cb)
        self.create_subscription(String, "turn_completion", self._on_turn_hint, 10, callback_group=cb)
        self.create_subscription(Bool, "robot_speaking", self._on_robot_speaking, 10, callback_group=cb)
        self.create_subscription(Bool, "synth_active", self._on_synth_active, 10, callback_group=cb)
        self.create_subscription(String, "speech_done", self._on_speech_done, 20, callback_group=cb)

        self._speak_pub = self.create_publisher(String, "speak_request", 10)
        self._event_pub = self.create_publisher(String, "conversation_event", 20)
        self._text_pub = self.create_publisher(String, "coach_text_response", 10)
        self._face_pub = self.create_publisher(String, "face_expression", 10)
        self._user_speaking_pub = self.create_publisher(Bool, "user_speaking", 10)
        self._cancel_client = self.create_client(Trigger, "speech_cancel",
                                                 callback_group=cb)
        self._primitive_client = self.create_client(
            ExecutePrimitive, "execute_primitive", callback_group=cb)

        self.create_timer(0.1, self._tick, callback_group=cb)
        self._face_reset_timer = self.create_timer(
            1.5, self._face_reset_once, callback_group=cb)

        self.declare_parameter("allow_duplicate", False)
        if not bool(self.get_parameter("allow_duplicate").value):
            self._dup_timer = self.create_timer(3.0, self._check_duplicate,
                                                callback_group=cb)

        self.get_logger().info(
            f"dialog_manager ready (condition={self._condition})")
        self.get_logger().info(f"trace -> {self._trace.path}")
        self._emit("connected")
        latched = QoSProfile(depth=1)
        latched.durability = DurabilityPolicy.TRANSIENT_LOCAL
        self._session_pub = self.create_publisher(String, "session_info", latched)
        self._session_pub.publish(String(data=json.dumps({
            "session_dir": self._trace.session_dir,
            "session_id": self._trace.session_id})))

    def _load_api_key(self) -> str:
        return load_openai_key(str(self.get_parameter("api_key_file").value))


    def _on_asr_final(self, msg: String) -> None:
        text = (msg.data or "").strip()
        if not text:
            return
        if text.startswith("{"):
            try:
                text = str(json.loads(text).get("text", "")).strip()
            except (json.JSONDecodeError, TypeError):
                pass
        if not text:
            return

        if self._task_gate is False:
            return

        if self._robot_speaking and not self._allow_barge:
            return

        late_final = (self._last_commit is not None
                      and time.time() - self._last_commit[2]
                      <= self._late_final_grace)

        if self._robot_speaking and not self._barged_this_utterance \
                and not late_final:
            self._trace.add_event("echo_rejected", text=text, reason="mid-speech")
            self.get_logger().info(f"[echo] dropped mid-speech final: {text[:50]!r}")
            return

        if self._reject_echo and self._is_echo(text):
            self._stats["echo_rejected"] += 1
            self._trace.add_event("echo_rejected", text=text)
            self.get_logger().warn(f"[echo] ignoring the robot's own voice: {text[:50]!r}")
            return

        replay_dropped = 0
        with self._lock:
            tail = self._pending_user.strip().lower()
            if tail and tail.endswith(text.strip().lower()):
                self._last_speech_at = time.time()
                return
            if tail:
                kept = strip_overlap(self._pending_user, text)
                replay_dropped = len(text.split()) - len(kept.split())
                text = kept
            self._pending_user = (self._pending_user + " " + text).strip()
        self._last_speech_at = time.time()
        if replay_dropped:
            self._trace.add_event("asr_replay_stripped",
                                  dropped_words=replay_dropped,
                                  kept=text[:80])
            if not text:
                return

        if late_final and (self._synth_active or self._robot_speaking
                           or self._thinking):
            self._late_final_regret(text)
        with self._lock:
            pending = self._pending_user
        if pending and not self._robot_speaking and not self._thinking:
            self._speculate(pending)


    def _speculate(self, pending: str) -> None:
        if len(pending) < self._min_chars:
            return
        adaptive = dict(self._gen.adaptive)
        with self._lock:
            if self._spec_text == pending and self._spec_adaptive == adaptive:
                return
            self._spec_text = pending
            self._spec_adaptive = adaptive
            self._spec_ctx_epoch = self._ctx_epoch
            history = list(self._history)

            def run(text=pending, hist=history, targets=adaptive):
                return self._gen.reply(hist, text, targets)

            if self._spec_future is not None:
                self._spec_future.cancel()
            fut = self._spec_pool.submit(run)
            self._spec_future = fut

        def on_done(f):
            with self._lock:
                superseded = self._spec_future is not f
            if superseded:
                self._book_wasted(f)
        fut.add_done_callback(on_done)

    def _book_wasted(self, f) -> None:
        with self._lock:
            if getattr(f, "consumed", False) or getattr(f, "booked", False):
                return
            f.booked = True
        try:
            result = f.result()
        except Exception:
            return
        if result.get("usage"):
            self._cost.add_chat(result["usage"], item="reply_speculation_wasted")

    def _take_speculation(self, user_text: str):
        with self._lock:
            fut = self._spec_future
            stale_targets = self._spec_adaptive != self._gen.adaptive
            match = (self._spec_text == user_text and fut is not None
                     and self._spec_ctx_epoch == self._ctx_epoch
                     and not stale_targets)
            if match:
                fut.consumed = True
            self._spec_text = None
            self._spec_adaptive = None
            self._spec_future = None
        if fut is not None and not match:
            self._trace.add_event("speculation_discarded",
                                  stale_targets=stale_targets)
            if fut.done():
                self._book_wasted(fut)
        return fut if match else None

    def _is_echo(self, text: str) -> bool:
        quiet_for = (time.time() - self._robot_silent_at) if self._robot_silent_at else 1e9
        if not self._robot_speaking and quiet_for > self._echo_window:
            return False
        return is_own_voice(text, self._trace.recent_assistant_text(max_turns=2),
                            mode="ngram" if self._echo_ngram else "bag")

    def _on_vad(self, msg: Bool) -> None:
        was, self._vad = self._vad, bool(msg.data)
        if self._vad:
            self._last_speech_at = time.time()
            self._turn_hint = None
            if not was:
                self._user_speaking_pub.publish(Bool(data=True))
                if self._robot_speaking and self._allow_barge:
                    self._human_barge_in()
                elif self._synth_active and not self._robot_speaking \
                        and self._allow_barge:
                    self._pre_audio_regret()
        elif was:
            self._user_speaking_pub.publish(Bool(data=False))

    def _on_task_active(self, msg: Bool) -> None:
        was, self._task_gate = self._task_gate, bool(msg.data)
        if was != self._task_gate:
            self.get_logger().info(
                "task gate: robot may %s" %
                ("talk" if self._task_gate else "NOT talk"))
            if self._task_gate is True and not self._intro_done:
                self._intro_done = True
                self._intro_timer = self.create_timer(0.8, self._speak_intro)
            if was is True and self._task_gate is False:
                self._reset_face()
                self._late_face_timer = self.create_timer(
                    2.0, self._late_face_reset)

    def _late_face_reset(self) -> None:
        self._late_face_timer.cancel()
        self._reset_face()

    def _speak_intro(self) -> None:
        self._intro_timer.cancel()
        if self._task_gate is not True:
            return
        task = str(self.get_parameter("task_name").value).strip()
        text = INTROS.get(task, INTROS[""])
        with self._lock:
            self._history.append(("robot", text))
        self._trace.add_turn("robot", text, latency_ms=0.0)
        self._trace.add_event("intro_spoken", task=task or "practice")
        self._text_pub.publish(String(data=text))
        self._emit("robot_turn", text=text)
        self.get_logger().info(f"[robot/intro] {text[:80]}")
        threading.Thread(target=self._express, args=(text,),
                         daemon=True).start()
        self._speak(text, kind="reply")

    def _face_reset_once(self) -> None:
        self._face_reset_timer.cancel()
        self._reset_face()

    def _reset_face(self) -> None:
        self._face_pub.publish(String(data="reset"))
        self._trace.add_event("face_reset")

    def _on_ui_context(self, msg: String) -> None:
        self._gen.live_context = msg.data or ""
        with self._lock:
            self._ctx_epoch += 1

    def _update_clock(self) -> None:
        if self._convo_t0 is None:
            return
        elapsed = int(time.time() - self._convo_t0)
        self._gen.clock_text = (
            f"CONVERSATION CLOCK: this conversation has been running for "
            f"about {elapsed // 60}m {elapsed % 60:02d}s.")

    def _on_style(self, msg: String) -> None:
        if not msg.data:
            self._gen.adaptive = {}
        else:
            try:
                update = json.loads(msg.data)
            except (json.JSONDecodeError, TypeError):
                return
            self._gen.adaptive = {**self._gen.adaptive, **update}
        with self._lock:
            pending = self._pending_user
        if pending and not self._robot_speaking and not self._thinking:
            self._speculate(pending)

    def _on_rate_wpm(self, msg: Float32) -> None:
        self._rate_target_wpm = float(msg.data)

    def _on_ui_event(self, msg: String) -> None:
        try:
            d = json.loads(msg.data)
        except (json.JSONDecodeError, TypeError):
            return
        kind = str(d.pop("kind", "ui_event"))
        d.pop("time", None)
        self._trace.add_event(kind, **d)
        self._emit(kind, **d)

    def _on_turn_hint(self, msg: String) -> None:
        bits = (msg.data or "").split(",")
        kind = bits[0].strip().lower()
        if kind not in ("pending", "complete", "incomplete"):
            return
        try:
            value = float(bits[1]) if len(bits) > 1 else 0.0
        except ValueError:
            value = 0.0
        self._turn_hint = (kind, value, time.time())

    def _on_robot_speaking(self, msg: Bool) -> None:
        was, self._robot_speaking = self._robot_speaking, bool(msg.data)
        if self._robot_speaking and not was:
            self._barged_this_utterance = False
            self._trace.add_event("speech_onset")
            self._face_pub.publish(String(data="talking"))
        elif was and not self._robot_speaking:
            self._robot_silent_at = time.time()
            self._face_pub.publish(String(data="stopTalking"))

    def _on_synth_active(self, msg: Bool) -> None:
        self._synth_active = bool(msg.data)
        self._synth_latched_at = 0.0

    def _on_speech_done(self, msg: String) -> None:
        try:
            d = json.loads(msg.data)
        except (json.JSONDecodeError, TypeError):
            return
        total = d.get("tts_seconds_total")
        if isinstance(total, (int, float)):
            delta = max(0.0, float(total) - self._tts_seconds_seen)
            self._tts_seconds_seen = float(total)
            self._cost.add_tts_audio(delta)
            self._calibrate_voice_sps(delta)

    def _calibrate_voice_sps(self, audio_s: float) -> None:
        cal, self._pending_cal = self._pending_cal, None
        if cal is None or audio_s <= 0.1:
            return
        exp = cal["expected_s"]
        if not (0.5 * exp <= audio_s <= 1.5 * exp):
            return
        sample = cal["syllables"] / (audio_s * cal["mult"])
        if not (2.0 <= sample <= 9.0):
            return
        self._voice_sps += self._sps_alpha * (sample - self._voice_sps)
        self._trace.add_event("voice_sps_update", sample=round(sample, 3),
                              voice_sps=round(self._voice_sps, 3),
                              audio_s=round(audio_s, 2))


    def _tick(self) -> None:
        if self._synth_active and not self._robot_speaking \
                and self._synth_latched_at \
                and time.time() - self._synth_latched_at > 5.0:
            self.get_logger().warn("synth_active latch expired; clearing")
            self._synth_active = False
            self._synth_latched_at = 0.0
        if self._task_gate is False:
            return
        if self._thinking or self._robot_speaking or self._synth_active:
            return
        with self._lock:
            pending = self._pending_user.strip()
        if len(pending) < self._min_chars:
            return
        if self._vad:
            return

        silence = time.time() - self._last_speech_at
        hint = self._turn_hint
        kind = hint[0] if hint else None

        if kind == "complete":
            ready = silence > self._fast_commit
        elif kind == "incomplete" and self._incomplete_extend > 0:
            ready = silence >= self._incomplete_extend
        elif kind == "pending" and self._hold_budget > 0 \
                and hint[1] <= self._hold_budget:
            ready = silence >= self._turn_silence + self._hold_budget
        else:
            ready = silence >= self._turn_silence
        if not ready:
            return

        with self._lock:
            user_text = self._pending_user.strip()
            self._pending_user = ""
        self._last_commit_kind = kind
        self._trace.add_event("commit_decision", verdict=kind or "silence",
                              silence_s=round(silence, 2))
        self._turn_hint = None
        if not user_text:
            return

        self._thinking = True
        threading.Thread(target=self._respond, args=(user_text,), daemon=True).start()

    def _respond(self, user_text: str) -> None:
        try:
            self._trace.add_turn("user", user_text)
            self._emit("user_turn", text=user_text)
            if self._convo_t0 is None:
                self._convo_t0 = time.time()
            self.get_logger().info(f"[user] {user_text}")
            if self._thinking_behavior:
                self._face_pub.publish(String(data="thinking"))

            spec = self._take_speculation(user_text)
            if spec is not None:
                try:
                    result = spec.result(timeout=60.0)
                except Exception as exc:
                    result = {"text": "", "latency_ms": 0.0,
                              "error": f"speculation: {exc}", "usage": None}
            else:
                with self._lock:
                    history = list(self._history)
                result = self._gen.reply(history, user_text)
            self._cost.add_chat(result.get("usage"), item="reply")
            prev_robot = next((t for r, t in reversed(self._history)
                               if r == "robot"), "")
            self._history.append(("user", user_text))

            if result["error"]:
                self.get_logger().error(f"response failed: {result['error']}")
                self._trace.add_event("response_error", error=result["error"])
                return
            text = result["text"]
            if not text:
                return

            self._history.append(("robot", text))
            self._history = self._history[-20:]
            self._last_commit = (user_text, text, time.time())
            threading.Thread(target=self._update_ledger_traced,
                             args=(prev_robot, user_text, text),
                             daemon=True).start()

            if self._floor_lost_before_delivery():
                self._stats["replies_regretted"] += 1
                self._trace.add_event("reply_regretted", stage="pre_speak",
                                      text=text[:80])
                self._emit("reply_regretted", stage="pre_speak")
                self.get_logger().info(
                    "[regret] user resumed before delivery; reply withheld")
                self._maybe_recover_false_commit()
                return

            self._stats["turns"] += 1
            self._trace.add_turn("robot", text, latency_ms=round(result["latency_ms"], 1))
            self._text_pub.publish(String(data=text))
            self._emit("robot_turn", text=text)
            self.get_logger().info(f"[robot] {text[:80]}")
            threading.Thread(target=self._express, args=(text,),
                             daemon=True).start()
            self._speak(text, kind="reply")
        finally:
            self._thinking = False

    def _update_ledger_traced(self, prev_robot: str, user_text: str,
                              robot_text: str) -> None:
        try:
            snap = self._gen.update_contest_ledger(prev_robot, user_text,
                                                   robot_text)
        except Exception as exc:
            self.get_logger().warn(f"contest ledger update failed: {exc}")
            return
        if snap:
            self._trace.add_event("contest_ledger", **snap)

    def _floor_lost_before_delivery(self) -> bool:
        def resumed() -> bool:
            with self._lock:
                pending = bool(self._pending_user.strip())
            return self._vad or pending
        if resumed():
            return True
        if self._last_commit_kind == "complete" or self._floor_check_s <= 0:
            return False
        deadline = time.time() + self._floor_check_s
        while time.time() < deadline:
            if resumed():
                return True
            time.sleep(0.03)
        return resumed()


    def _speak(self, text: str, *, kind: str = "reply") -> None:
        self._synth_active = True
        self._synth_latched_at = time.time()
        if self._rate_target_wpm is not None:
            words = len(text.split())
            units = count_speech_units(text)
            speed = tts_multiplier(self._rate_target_wpm, words, units,
                                   self._voice_sps,
                                   lo=self._mult_lo, hi=self._mult_hi)
            self._pending_cal = {"syllables": units, "mult": speed,
                                 "expected_s": units / (self._voice_sps * speed)}
            self._trace.add_event(
                "rate_actuation", target_wpm=round(self._rate_target_wpm, 1),
                words=words, units=units, mult=round(speed, 3),
                voice_sps=round(self._voice_sps, 3))
        else:
            speed = 1.0
        self._speak_pub.publish(String(data=json.dumps({
            "kind": kind,
            "text": text,
            "instructions": "",
            "speed": speed,
        }, ensure_ascii=False)))


    def _check_duplicate(self) -> None:
        self._dup_timer.cancel()
        mine = self.get_name()
        others = [n for n, ns in self.get_node_names_and_namespaces()
                  if n == mine]
        if len(others) > 1:
            self.get_logger().fatal(
                f"another '{mine}' is already running — a second instance makes "
                "every reply play twice (overlapping speech). Exiting. Use "
                "allow_duplicate:=true only if you truly want two.")
            os._exit(2)

    def _human_barge_in(self) -> None:
        self._barged_this_utterance = True
        continuation = (
            self._last_commit is not None
            and time.time() - self._last_commit[2] <= self._recover_s
            and self._last_commit_kind != "complete")
        self._maybe_recover_false_commit()
        if self._cancel_client.service_is_ready():
            self._cancel_client.call_async(Trigger.Request())
        else:
            self.get_logger().warn("speech_cancel unavailable; robot will talk on")
        if continuation:
            self._stats["user_continuations"] += 1
            self._trace.add_event("user_continuation")
            self._emit("user_continuation")
            self.get_logger().info("[continuation] premature commit; user kept the floor")
        else:
            self._stats["human_barge_ins"] += 1
            self._trace.add_event("user_interrupted_robot")
            self._emit("user_interrupted_robot")
            self.get_logger().info("[interrupted] user took the floor")

    def _late_final_regret(self, tail_text: str) -> None:
        self._barged_this_utterance = True
        self._maybe_recover_false_commit()
        if self._cancel_client.service_is_ready():
            self._cancel_client.call_async(Trigger.Request())
        self._synth_active = False
        self._synth_latched_at = 0.0
        self._stats["user_continuations"] += 1
        self._trace.add_event("late_final_continuation", text=tail_text[:80])
        self._emit("late_final_continuation", text=tail_text[:80])
        self.get_logger().info(
            f"[late-final] transcript tail arrived after commit: {tail_text[:50]!r} "
            "— reply withdrawn, turn merged")

    def _pre_audio_regret(self) -> None:
        self._barged_this_utterance = True
        self._maybe_recover_false_commit()
        if self._cancel_client.service_is_ready():
            self._cancel_client.call_async(Trigger.Request())
        self._synth_active = False
        self._synth_latched_at = 0.0
        self._stats["replies_regretted"] += 1
        self._trace.add_event("reply_regretted", stage="pre_audio")
        self._emit("reply_regretted", stage="pre_audio")
        self.get_logger().info("[regret] user resumed before audio; reply cancelled silently")

    def _maybe_recover_false_commit(self) -> None:
        if self._recover_s <= 0 or self._last_commit is None:
            return
        user_text, robot_text, at = self._last_commit
        if time.time() - at > self._recover_s:
            return
        self._last_commit = None
        with self._lock:
            if self._history[-2:] == [("user", user_text), ("robot", robot_text)]:
                del self._history[-2:]
            cont = strip_overlap(user_text, self._pending_user)
            self._pending_user = (user_text + " " + cont).strip()
        self._stats["false_commits_recovered"] += 1
        self._trace.add_event("false_commit_recovered", text=user_text)
        self._emit("false_commit_recovered", text=user_text)
        self.get_logger().info(
            f"[recover] premature commit; merging continuation onto {user_text[:40]!r}")

    def _express(self, text: str) -> None:
        if self._task_gate is False:
            return
        if self._gesture_behavior:
            behavior = self._gen.behavior_for(text)
            expression = behavior["expression"]
            gesture = behavior["gesture"]
            if gesture != "none" and self._primitive_client.service_is_ready():
                req = ExecutePrimitive.Request()
                req.function_name = gesture
                req.start_at = 0.0
                self._primitive_client.call_async(req)
                self._trace.add_event("gesture", value=gesture)
                self._emit("gesture", value=gesture)
        else:
            expression = self._gen.expression_for(text)
        if self._thinking_behavior:
            expression = vary_expression(expression, self._last_expr,
                                         self._expr_repeats)
            if expression == self._last_expr:
                self._expr_repeats += 1
            else:
                self._last_expr, self._expr_repeats = expression, 1
            self._face_pub.publish(String(data=expression))
            self._trace.add_event("expression", value=expression)
        elif expression != "neutral":
            self._face_pub.publish(String(data=expression))
            self._trace.add_event("expression", value=expression)


    def _start_video(self) -> None:
        setp = self.create_client(SetParameters, "/video_saver/set_parameters")
        start = self.create_client(SetBool, "start_recording")
        if not setp.wait_for_service(timeout_sec=10.0) \
                or not start.wait_for_service(timeout_sec=5.0):
            self.get_logger().warn(
                "video_saver unavailable — session will be trace-only")
            return
        param = Parameter(name="output_directory", value=ParameterValue(
            type=ParameterType.PARAMETER_STRING,
            string_value=self._trace.session_dir))
        setp.call_async(SetParameters.Request(parameters=[param]))
        time.sleep(0.5)
        req = SetBool.Request(); req.data = True
        start.call_async(req)
        self._video_stop_client = self.create_client(
            SetBool, "stop_recording")
        self._trace.add_event("video_recording_started",
                              directory=self._trace.session_dir)
        self.get_logger().info(
            f"video recording -> {self._trace.session_dir}")

    def _stop_video(self) -> None:
        try:
            client = getattr(self, "_video_stop_client", None)
            if client is not None and client.service_is_ready():
                req = SetBool.Request(); req.data = True
                client.call_async(req)
                time.sleep(1.5)
        except Exception:
            pass


    def _emit(self, kind: str, **fields: Any) -> None:
        payload = {"kind": kind, "time": time.time()}
        payload.update(fields)
        self._event_pub.publish(String(data=json.dumps(payload, ensure_ascii=False)))

    def destroy_node(self) -> bool:
        self._stop_video()
        self.get_logger().info(f"dialog_manager stats: {self._stats}")
        self.get_logger().info(self._cost.summary_line())
        try:
            self._trace.close()
        except Exception:
            pass
        return super().destroy_node()


def main(args: Optional[list] = None) -> None:
    rclpy.init(args=args)
    node = DialogManager()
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
