from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime
from typing import Any, Dict, List, Optional


class TraceLogger:

    def __init__(self, trace_dir: str, *, prefix: str = "conversation_runtime_trace",
                 condition: Optional[Dict[str, Any]] = None,
                 session_info: Optional[Dict[str, Any]] = None,
                 cost: Optional[Any] = None) -> None:
        self._lock = threading.Lock()
        self.cost = cost
        self._dir = trace_dir
        os.makedirs(self._dir, exist_ok=True)

        self.session_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.session_dir = os.path.join(self._dir, f"{prefix}_{self.session_id}")
        os.makedirs(self.session_dir, exist_ok=True)
        self.path = os.path.join(self.session_dir, "trace.json")

        self._data: Dict[str, Any] = {
            "session_id": self.session_id,
            "created_at": time.time(),
            "updated_at": time.time(),
            "condition": dict(condition or {}),
            "session_info": dict(session_info or {}),
            "chat_history": [],
            "decision_trace": [],
            "events": [],
        }
        self._write()


    def _write(self) -> None:
        self._data["updated_at"] = time.time()
        if self.cost is not None:
            self._data["cost"] = self.cost.snapshot()
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self._data, f, indent=2, ensure_ascii=False)
        os.replace(tmp, self.path)

    @staticmethod
    def _jsonable(value: Any) -> Any:
        try:
            json.dumps(value)
            return value
        except (TypeError, ValueError):
            return str(value)


    def add_turn(self, role: str, text: str, **fields: Any) -> None:
        with self._lock:
            entry = {"role": role, "text": text, "time": time.time()}
            entry.update({k: self._jsonable(v) for k, v in fields.items()})
            self._data["chat_history"].append(entry)
            self._write()

    def add_decision(self, *, live_text: str, verdict: Dict[str, Any],
                     recent_context: List[str], latency_ms: Optional[float] = None,
                     spoken: str = "", **fields: Any) -> None:
        with self._lock:
            entry = {
                "step": len(self._data["decision_trace"]) + 1,
                "time": time.time(),
                "live_text": live_text,
                "recent_context": recent_context,
                "verdict": self._jsonable(verdict),
                "latency_ms": latency_ms,
                "spoken": spoken,
            }
            entry.update({k: self._jsonable(v) for k, v in fields.items()})
            self._data["decision_trace"].append(entry)
            self._write()

    def add_event(self, kind: str, **fields: Any) -> None:
        with self._lock:
            entry = {"kind": kind, "time": time.time()}
            entry.update({k: self._jsonable(v) for k, v in fields.items()})
            self._data["events"].append(entry)
            self._write()

    def recent_context(self, max_turns: int = 8) -> List[str]:
        with self._lock:
            return [f"[{t['role']}] {t['text']}"
                    for t in self._data["chat_history"][-max_turns:]]

    def recent_assistant_text(self, max_turns: int = 2) -> str:
        with self._lock:
            said = [t["text"] for t in self._data["chat_history"]
                    if t.get("role") == "robot"]
            return " ".join(said[-max_turns:])

    def close(self) -> None:
        with self._lock:
            self._write()
