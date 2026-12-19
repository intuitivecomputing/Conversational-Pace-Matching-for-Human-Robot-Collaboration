from __future__ import annotations

import json
import os
import re
import threading
import time
from typing import Any, Dict, List, Optional

import rclpy
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile
from std_msgs.msg import Bool, String
from std_srvs.srv import Trigger

from pace_matching.credentials import DEFAULT_OPENAI_KEY_FILE, load_openai_key
from pace_matching.firebase_rest import FirebaseREST, SERVER_TS

ITEMS_BY_TASK = {
    "task2": {
        "flashlight": "Flashlight (4-battery size)",
        "jackknife": "Jackknife",
        "air_map": "Sectional air map of the area",
        "raincoat": "Plastic raincoat (large size)",
        "compass": "Magnetic compass",
        "first_aid": "Compress kit with gauze (first-aid)",
        "pistol": ".45 caliber pistol (loaded)",
        "parachute": "Parachute (red and white)",
        "salt_tablets": "Bottle of salt tablets (1000 tablets)",
        "water": "1 quart of water per person",
        "animals_book": "Book: 'Edible Animals of the Desert'",
        "sunglasses": "Sunglasses (one pair per person)",
        "vodka": "2 quarts of 180-proof vodka",
        "overcoat": "1 overcoat per person",
        "cosmetic_mirror": "Cosmetic mirror",
    },
    "task3": {
        "compass": "Magnetic compass",
        "food_bars": "High-calorie food bars",
        "shelter_tarp": "Emergency shelter tarp",
        "sat_messenger": "Emergency satellite messenger",
        "flashlight": "Flashlight (with spare batteries)",
        "cord": "15-meter utility cord",
        "matches": "Waterproof matches",
        "water_bottle": "Insulated water bottle",
        "whistle": "Emergency whistle",
        "cooking_pot": "Metal cooking pot",
        "first_aid": "First-aid kit with gauze",
        "sleeping_bag": "Insulated sleeping bag",
        "signal_panel": "Orange signal panel",
        "camp_stove": "Compact camp stove",
        "area_map": "Sectional map of the area",
    },
}
KIT_SIZE = 8

_GROUND_STOP = {"the", "and", "with", "per", "of", "for", "one", "two",
                "kit", "book", "bottle", "pair", "person", "size", "large",
                "area", "quart", "quarts", "caliber", "proof", "spare",
                "batteries", "battery", "first", "red", "white", "loaded",
                "emergency", "insulated", "waterproof", "compact", "metal",
                "high", "calorie"}


def grounded_ids(text: str, items: Dict[str, str]) -> set:
    low = " " + re.sub(r"[^a-z0-9]+", " ", text.lower()) + " "
    compact = re.sub(r" ", "", low)
    out = set()
    for iid, label in items.items():
        words = set(re.sub(r"[^a-z0-9]+", " ", label.lower()).split())
        words |= set(iid.split("_"))
        words.add(iid.replace("_", " "))
        for w in words:
            if len(w) < 4 or w in _GROUND_STOP:
                continue
            if f" {w} " in low or w.replace(" ", "") in compact:
                out.add(iid)
                break
    return out


def apply_board_ops(kit: List[str], ops: List[Dict[str, Any]],
                    items: Dict[str, str], grounded: set,
                    kit_size: int = KIT_SIZE):
    new_kit = list(kit)
    applied: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []

    def _rank(op) -> Optional[int]:
        try:
            return max(1, int(op.get("rank")))
        except (TypeError, ValueError):
            return None

    order = {"remove": 0, "move": 1, "add": 2}
    swap_room = sum(1 for o in ops
                    if str(o.get("op")) == "add" and o.get("id") in items
                    and o.get("id") in grounded and o.get("id") not in new_kit)
    for op in sorted(ops[:6], key=lambda o: order.get(str(o.get("op")), 9)):
        kind, iid = str(op.get("op")), op.get("id")
        if iid not in items or kind not in order:
            rejected.append({**op, "why": "unknown"})
            continue
        if kind == "remove":
            if iid not in new_kit:
                rejected.append({**op, "why": "not_packed"})
                continue
            if iid not in grounded:
                if swap_room > 0 and len(new_kit) >= kit_size:
                    swap_room -= 1
                else:
                    rejected.append({**op, "why": "not_mentioned"})
                    continue
            new_kit.remove(iid)
            applied.append(op)
        elif kind == "move" or (kind == "add" and iid in new_kit):
            if iid not in new_kit:
                rejected.append({**op, "why": "not_packed"})
                continue
            r = _rank(op)
            if r is None:
                rejected.append({**op, "why": "no_rank"})
                continue
            new_kit.remove(iid)
            new_kit.insert(min(r - 1, len(new_kit)), iid)
            applied.append(op)
        else:
            if iid not in grounded:
                rejected.append({**op, "why": "not_mentioned"})
                continue
            if len(new_kit) >= kit_size:
                rejected.append({**op, "why": "kit_full"})
                continue
            r = _rank(op) or (len(new_kit) + 1)
            new_kit.insert(min(r - 1, len(new_kit)), iid)
            applied.append(op)
    return new_kit, applied, rejected


def board_ops_prompt(items: Dict[str, str], kit: List[str], bench: List[str],
                     prev_robot: str, user_text: str, robot_text: str,
                     kit_size: int = KIT_SIZE) -> str:
    catalog = "\n".join(f"{k}: {v}" for k, v in items.items())
    ranked = json.dumps([{"rank": n, "id": i} for n, i in enumerate(kit, 1)])
    notes = []
    low_u = user_text.lower().strip()
    agrees = bool(re.match(
        r"^(yeah|yes|sure|great|sounds good|that sounds good)\b", low_u)) or (
        bool(re.match(r"^(okay|ok)\b", low_u)) and not re.match(
            r"^(okay|ok)[,.!\s]+(but|why|what|how|wait|no|hmm|so)\b", low_u))
    if agrees and prev_robot.strip():
        notes.append(
            "NOTE: the user's turn OPENS WITH AGREEMENT — every placement "
            "the previous assistant turn proposed or defended is now "
            "settled; emit ops for ALL of them (even if the user then "
            "moves on to a new topic).")
    if robot_text.rstrip().endswith("?"):
        notes.append(
            "NOTE: the latest assistant turn ends with a question — the "
            "placement that question asks about is NOT settled yet, but "
            "placements the assistant itself confirmed earlier in the "
            "same turn (\"let's add X\") still count.")
    return (
        "You maintain a shared survival-kit board during a collaborative "
        "conversation. Items (id: label):\n" + catalog +
        f"\n\nBackpack now, ranked, 1 = most important (max {kit_size}): "
        f"{ranked}\nAvailable (not packed): {json.dumps(bench)}\n\n"
        f"Previous assistant turn (context only): {prev_robot[:400]}\n"
        "Latest exchange:\n"
        f"User: {user_text[:600]}\nAssistant: {robot_text[:900]}\n\n"
        'Return json {"ops": [...]}. "ops" = ONLY board '
        "edits that became SETTLED "
        "in the latest exchange. Allowed ops:\n"
        '  {"op":"add","id":ID,"rank":N}   item enters the backpack at rank '
        "N (no rank stated? use the lowest empty rank — never skip the op)\n"
        '  {"op":"remove","id":ID}         item leaves the backpack\n'
        '  {"op":"move","id":ID,"rank":N}  packed item changes rank\n'
        "Decision test — an edit is SETTLED only when one side proposed it "
        "and the OTHER side accepted it:\n"
        "- the user's turn opens with agreement (\"yeah\", \"okay\", "
        '"sounds good") -> whatever placements the PREVIOUS assistant turn '
        "proposed or was defending are now settled: emit ALL of their ops, "
        "even if the user then moves on to a new topic;\n"
        "- the assistant accepts the user's own proposal in this exchange "
        '(user: "maybe the parachute next" -> assistant: "Let\'s add it as '
        'sixth").\n'
        "NOT settled — produce NO op:\n"
        "- the latest assistant turn proposes/ranks items and then ASKS "
        '("Does that sound good?", "What do you think?") — the user has '
        "not answered yet; the acceptance will arrive in a later exchange;\n"
        "- the user asks why / pushes back and the assistant explains or "
        "defends — an explanation is not a decision;\n"
        '- alternatives still open ("maybe X or Y");\n'
        "- arguing an item is less important is NOT a removal — removals "
        "need an explicit take-it-out / replace-it statement about a "
        "PACKED item;\n"
        "- to swap A out for B when the pack is full, emit BOTH a remove of "
        "A and an add of B (name the one being taken out when you can).\n"
        "Examples:\n"
        '  Assistant: "I\'d put the mirror second. Sound good?" -> '
        '{"ops": []}  (proposed, not yet accepted)\n'
        '  Previous assistant turn proposed mirror second; User: "okay, '
        'sounds good" -> {"ops": [{"op":"add","id":"cosmetic_mirror",'
        '"rank":2}]}\n'
        '  User: "why do we need that?" Assistant: "<explains>" -> '
        '{"ops": []}\n'
        '  User: "maybe item_a next" Assistant: "Let\'s add it as sixth." '
        '-> {"ops": [{"op":"add","id":"item_a","rank":6}]}\n'
        "Most exchanges settle at most one or two items; if unsure, return "
        '{"ops": []}.'
        + ("\n" + "\n".join(notes) if notes else ""))


ANNOUNCE_3MIN = {
    "task2": "You notice smoke coming from the vehicle, and it appears that "
             "the vehicle may explode in 3 minutes. Hurry up!",
    "task3": "The wind is rising sharply - a whiteout will hit in about "
             "3 minutes. Hurry up!",
}
DURATION_DEFAULTS = {"task2": 360, "task3": 300, "practice": 90}

ANNOUNCE_90S = "Only 90 seconds left. Hurry up!"
ANNOUNCE_END = "Time is up. Please stop here."


class TaskUIBridge(Node):
    def __init__(self) -> None:
        super().__init__("task_ui")
        self.declare_parameter("task_name", "")
        self.declare_parameter("db_url",
                               "https://YOUR-PROJECT-default-rtdb.firebaseio.com")
        self.declare_parameter("namespace", "ella_ui")
        self.declare_parameter(
            "google_sa", "/root/firebase_service_account.json")
        self.declare_parameter("api_key_file", DEFAULT_OPENAI_KEY_FILE)
        self.declare_parameter("duration_s", -1)
        self.declare_parameter("end_shutdown_s", 10.0)
        self.declare_parameter("robot_time_aware", True)

        self.task = str(self.get_parameter("task_name").value).strip()
        self._items = ITEMS_BY_TASK.get(self.task, {})
        if self.task not in ("task2", "task3", "practice"):
            self.get_logger().fatal(
                "task_ui needs task_name task2|task3|practice, "
                f"got {self.task!r}")
            raise SystemExit(2)
        self._ns = str(self.get_parameter("namespace").value).strip("/")
        self._duration = int(self.get_parameter("duration_s").value)
        if self._duration <= 0:
            self._duration = DURATION_DEFAULTS.get(self.task, 300)
        self._root = f"{self._ns}/{self.task}"

        self._fb = FirebaseREST(str(self.get_parameter("db_url").value),
                                str(self.get_parameter("google_sa").value))

        from openai import OpenAI
        self._oa = OpenAI(api_key=load_openai_key(
            str(self.get_parameter("api_key_file").value)))

        self._doc: Dict[str, Any] = {}
        self._doc_lock = threading.Lock()
        self._last_user = ""
        self._prev_robot = ""
        self._announced: Dict[str, bool] = {}
        self._started_at_ms: Optional[float] = None
        self._end_shutdown_s = float(self.get_parameter("end_shutdown_s").value)
        self._time_aware = bool(self.get_parameter("robot_time_aware").value)
        self._end_timer: Optional[threading.Timer] = None
        self._stop = threading.Event()

        self._ctx_pub = self.create_publisher(String, "task_ui_context", 10)
        self._event_pub = self.create_publisher(String, "ui_event", 20)
        self.create_subscription(String, "conversation_event", self._on_convo, 20)
        latched = QoSProfile(depth=1)
        latched.durability = DurabilityPolicy.TRANSIENT_LOCAL
        self._active_pub = self.create_publisher(Bool, "task_active", latched)
        self._cancel_client = self.create_client(Trigger, "speech_cancel")

        self._reset_state()
        self._active_pub.publish(Bool(data=False))
        threading.Thread(target=self._fb.listen,
                         args=(self._root, self._on_doc, self._stop),
                         kwargs={"on_error": lambda e: self.get_logger().warn(f"SSE: {e}")},
                         daemon=True).start()
        threading.Thread(target=self._poll_loop, daemon=True).start()
        threading.Thread(target=self._timer_loop, daemon=True).start()
        self.get_logger().info(
            f"task_ui bridge up: {self.task} -> {self._root} "
            f"({self.get_parameter('db_url').value})")

    def _reset_state(self) -> None:
        self._alive_seq = 0
        base = {"meta": {"started_at": None, "duration_s": self._duration,
                         "launched_at": SERVER_TS,
                         "launch_id": f"{int(time.time() * 1000)}",
                         "alive_seq": 0}}
        if self.task == "practice":
            pass
        else:
            base["board"] = {"kit": None, "bench": list(self._items.keys()),
                             "by": "init", "at": SERVER_TS}
        try:
            self._fb.put(self._root, base)
            self.get_logger().info("fresh task state written to Firebase")
        except Exception as exc:
            self.get_logger().error(f"Firebase reset failed: {exc}")

    def _on_doc(self, doc: Any) -> None:
        with self._doc_lock:
            prev = self._doc
            self._doc = doc if isinstance(doc, dict) else {}
            board = (self._doc.get("board") or {})
            prev_board = (prev.get("board") or {})
            meta = self._doc.get("meta") or {}
        started = meta.get("started_at")
        if started != self._started_at_ms:
            self._started_at_ms = started
            self._announced = {}
            if self._end_timer is not None:
                self._end_timer.cancel()
                self._end_timer = None
            remaining = (self._task_duration() - (time.time() - started / 1000.0)) \
                if started else 0.0
            self._active_pub.publish(Bool(data=bool(started) and remaining > 0))
            if started:
                self._emit_event("task_timer_started", started_at=started)
            self._publish_context()
        if self.task in ("task2", "task3") and board.get("by") == "user" and (
                board.get("kit") != prev_board.get("kit")
                or board.get("bench") != prev_board.get("bench")):
            kit = [i for i in (board.get("kit") or []) if i in self._items]
            bench = [i for i in (board.get("bench") or []) if i in self._items]
            missing = [i for i in self._items if i not in kit and i not in bench]
            if missing:
                self._fb.patch(f"{self._root}/board",
                               {"bench": bench + missing, "at": SERVER_TS})
                self.get_logger().warn(
                    f"board was missing {missing} (stale UI write?) — restored")
            self._emit_event("ui_board_user_change",
                            kit=board.get("kit") or [], bench=board.get("bench") or [])
            self._publish_context()

    def _poll_loop(self) -> None:
        while not self._stop.is_set():
            self._stop.wait(0.5)
            try:
                doc = self._fb.get(self._root)
                if doc is not None:
                    self._on_doc(doc)
            except Exception:
                pass

    def _refresh_board_now(self) -> None:
        if self.task == "practice":
            return
        try:
            doc = self._fb.get(self._root)
            if doc is not None:
                self._on_doc(doc)
        except Exception:
            pass

    def _on_convo(self, msg: String) -> None:
        try:
            ev = json.loads(msg.data)
        except (json.JSONDecodeError, TypeError):
            return
        kind = ev.get("kind")
        if kind == "user_turn":
            self._last_user = str(ev.get("text", ""))
            threading.Thread(target=self._refresh_board_now,
                             daemon=True).start()
        elif kind == "robot_turn":
            text = str(ev.get("text", ""))
            prev = self._prev_robot
            self._prev_robot = text
            threading.Thread(target=self._after_reply,
                             args=(self._last_user, text, prev),
                             daemon=True).start()

    def _after_reply(self, user_text: str, robot_text: str,
                     prev_robot: str = "") -> None:
        if self.task == "practice":
            return
        try:
            self._extract_board(user_text, robot_text, prev_robot)
        except Exception as exc:
            self.get_logger().warn(f"UI extraction failed: {exc}")

    @staticmethod
    def _is_gpt5(model: str) -> bool:
        return (model or "").lower().startswith("gpt-5")

    def _micro(self, prompt: str, max_tokens: int = 200,
               model: str = "gpt-5.4-mini", effort: str = "none",
               timeout: float = 6.0) -> Dict[str, Any]:
        if self._is_gpt5(model):
            if effort != "none":
                kw = {"max_completion_tokens": max_tokens + 2000,
                      "reasoning_effort": effort}
            else:
                kw = {"max_completion_tokens": max_tokens,
                      "reasoning_effort": "none", "temperature": 0}
        else:
            kw = {"max_tokens": max_tokens, "temperature": 0}
        resp = self._oa.with_options(timeout=timeout, max_retries=1).chat.completions.create(
            model=model,
            response_format={"type": "json_object"},
            messages=[{"role": "user", "content": prompt}], **kw)
        return json.loads(resp.choices[0].message.content or "{}")

    def _extract_board(self, user_text: str, robot_text: str,
                       prev_robot: str = "") -> None:
        try:
            board = self._fb.get(f"{self._root}/board") or {}
        except Exception:
            with self._doc_lock:
                board = dict((self._doc.get("board") or {}))
        board_at = board.get("at")
        kit = [i for i in (board.get("kit") or []) if i in self._items]
        bench = [i for i in (board.get("bench") or []) if i in self._items]
        for i in self._items:
            if i not in kit and i not in bench:
                bench.append(i)
        out = self._micro(board_ops_prompt(self._items, kit, bench,
                                           prev_robot, user_text, robot_text),
                          max_tokens=220, model="gpt-5.4-mini",
                          effort="low", timeout=14.0)
        ops = [o for o in (out.get("ops") or []) if isinstance(o, dict)]
        if not ops:
            return
        grounded = grounded_ids(
            f"{prev_robot} {user_text} {robot_text}", self._items)
        new_kit, applied, rejected = apply_board_ops(kit, ops, self._items,
                                                     grounded)
        if rejected:
            self._emit_event("board_ops_rejected", ops=rejected)
            self.get_logger().info(f"board ops rejected: {rejected}")
        new_kit = list(dict.fromkeys(new_kit))[:KIT_SIZE]
        new_bench = [i for i in self._items if i not in new_kit]
        moved = [o["id"] for o in applied if o.get("id")]
        highlight = moved
        kit_changed = new_kit != kit and bool(applied)
        if not kit_changed:
            return
        try:
            if (self._fb.get(f"{self._root}/board/at") or None) != board_at:
                self.get_logger().info(
                    "board changed during extraction — skipping Ella's write")
                return
        except Exception:
            pass
        self._fb.put(f"{self._root}/board",
                     {"kit": new_kit, "bench": new_bench,
                      "by": "ella", "highlight": highlight, "at": SERVER_TS})
        with self._doc_lock:
            self._doc["board"] = {"kit": new_kit, "bench": new_bench, "by": "ella"}
        self._emit_event("ui_board_ella_change", kit=new_kit, ops=applied)
        self._publish_context()
        self._publish_context()

    def _task_duration(self) -> int:
        with self._doc_lock:
            meta = self._doc.get("meta") or {}
        try:
            d = int(meta.get("duration_s") or 0)
        except (TypeError, ValueError):
            d = 0
        return d if d > 0 else self._duration

    def _timer_loop(self) -> None:
        tick = 0
        while not self._stop.is_set():
            tick += 1
            if tick % 3 == 0:
                self._alive_seq += 1
                try:
                    self._fb.patch(f"{self._root}/meta",
                                   {"alive_seq": self._alive_seq,
                                    "alive_at": SERVER_TS})
                except Exception:
                    pass
            started = self._started_at_ms
            if started:
                remaining = self._task_duration() - (time.time() - started / 1000.0)
                schedule = ((("t0", 0.0, ANNOUNCE_END),)
                            if self.task == "practice" else
                            (("t180", 180.0, ANNOUNCE_3MIN[self.task]),
                             ("t90", 90.0, ANNOUNCE_90S),
                             ("t0", 0.0, ANNOUNCE_END)))
                for key, threshold, text in schedule:
                    if remaining <= threshold and not self._announced.get(key):
                        self._announced[key] = True
                        if remaining > threshold - 5.0 or key == "t0":
                            self._emit_event("task_announcement", text=text,
                                             remaining_s=round(max(0.0, remaining)))
                        self._publish_context()
                        if key == "t0":
                            self._active_pub.publish(Bool(data=False))
                            if self._cancel_client.service_is_ready():
                                self._cancel_client.call_async(Trigger.Request())
                            self.get_logger().info("time is up — robot muted")
                        if key == "t0" and self._end_shutdown_s > 0 \
                                and self._end_timer is None:
                            self.get_logger().info(
                                f"hard stop in {self._end_shutdown_s:.0f}s")
                            self._end_timer = threading.Timer(
                                self._end_shutdown_s, self._hard_stop)
                            self._end_timer.daemon = True
                            self._end_timer.start()
                if int(remaining) % 10 == 0:
                    self._publish_context()
            self._stop.wait(1.0)

    def _publish_context(self) -> None:
        if self.task == "practice":
            return
        lines: List[str] = ["LIVE TASK STATUS (shared screen both of you can see and change):"]
        with self._doc_lock:
            doc = dict(self._doc)
        if self.task in ("task2", "task3"):
            board = doc.get("board") or {}
            kit = [i for i in (board.get("kit") or []) if i in self._items]
            n = len(kit)
            if n >= KIT_SIZE:
                lines.append(f"BACKPACK COUNT: {n} of {KIT_SIZE} items are in — "
                             "the kit is COMPLETE; refine the order, add no more.")
            else:
                lines.append(f"BACKPACK COUNT: {n} of {KIT_SIZE} items are in — "
                             f"{KIT_SIZE - n} still to add.")
            if kit:
                ranked = "; ".join(f"{rk}. {self._items[i]}" for rk, i in enumerate(kit, 1))
                lines.append(f"Backpack now ({n}/{KIT_SIZE}, ranked): {ranked}.")
            else:
                lines.append(f"Backpack now (0/{KIT_SIZE}): empty — all 15 items still available.")
            bench = [self._items[i] for i in (board.get("bench") or []) if i in self._items]
            if kit and bench:
                lines.append("Still available: " + "; ".join(bench) + ".")
            if (board.get("by")) == "user":
                lines.append("The participant made the most recent change on the board.")

        if self._time_aware:
            started = self._started_at_ms
            if not started:
                lines.append("Task timer: not started yet.")
            else:
                dur = self._task_duration()
                remaining = max(0.0, dur - (time.time() - started / 1000.0))
                lines.append(f"Time remaining: about {int(remaining // 60)}m "
                             f"{int(remaining % 60)}s of the "
                             f"{dur // 60}-minute task.")
                if self._announced.get("t0"):
                    lines.append(f'ANNOUNCEMENT shown on screen: "{ANNOUNCE_END}" '
                                 "— wrap up immediately.")
                elif self._announced.get("t90"):
                    lines.append(f'ANNOUNCEMENT shown on screen: "{ANNOUNCE_90S}"')
                elif self._announced.get("t180"):
                    lines.append('ANNOUNCEMENT shown on screen: '
                                 f'"{ANNOUNCE_3MIN[self.task]}"')
        self._ctx_pub.publish(String(data="\n".join(lines)))

    def _hard_stop(self) -> None:
        import signal
        self._emit_event("task_hard_stop")
        self.get_logger().info("task over — shutting down the launch")
        time.sleep(1.0)
        try:
            os.kill(os.getppid(), signal.SIGINT)
        except Exception as exc:
            self.get_logger().error(f"hard stop failed: {exc}")

    def _emit_event(self, kind: str, **fields: Any) -> None:
        payload = {"kind": kind, "time": time.time()}
        payload.update(fields)
        self._event_pub.publish(String(data=json.dumps(payload, ensure_ascii=False)))

    def destroy_node(self) -> bool:
        self._stop.set()
        return super().destroy_node()


def main(args: Optional[list] = None) -> None:
    rclpy.init(args=args)
    node = TaskUIBridge()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
