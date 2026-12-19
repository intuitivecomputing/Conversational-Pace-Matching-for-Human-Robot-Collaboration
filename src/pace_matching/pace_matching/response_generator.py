from __future__ import annotations

import json
import os
import re
import threading
import time
from typing import Dict, List, Optional, Tuple

from pace_matching.pace_metrics import lexical_density

def _prompt_yaml_path() -> str:
    if os.environ.get("PACE_PROMPT_YAML"):
        return os.environ["PACE_PROMPT_YAML"]
    try:
        from ament_index_python.packages import get_package_share_directory
        path = os.path.join(get_package_share_directory("pace_matching"),
                            "config", "prompt.yaml")
        if os.path.exists(path):
            return path
    except Exception:
        pass
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                        "config", "prompt.yaml")


_prompt_cache: Optional[Dict] = None


REASONING_EFFORT = "none"


def _is_gpt5(model: str) -> bool:
    return (model or "").lower().startswith("gpt-5")


LANG_NAMES = {"en": "English"}

_BASE_PERSONA = (
    "You are Ella, a social robot, taking part in a live spoken conversation. "
    "As a helpful assistant, you by DEFAULT give friendly, informative spoken "
    "responses. This default holds UNLESS a specific target appears later in "
    "this prompt for the current reply. For example, a per-reply length "
    "target always OVERRIDES this default. Speak naturally and always reply "
    "in {lang}, whatever language the transcript appears to be in. No "
    "markdown, no bullet points, no lists."
)
_BASE_PRINCIPLES = (
    "A brief listening signal (\"mm-hm\", \"right\", \"okay\") does not take "
    "the floor, so you should continue in these cases.\n\n"
    "Keep it a genuine two-way conversation, not a lecture: on ALMOST EVERY "
    "turn, engage with what the person said and leave them an easy opening to "
    "respond, so the exchange keeps going back and forth rather than you "
    "closing every point yourself. There are many ways to do this — invite "
    "their view, ask what they would add or prefer, check whether they agree, "
    "build on their point, or raise a consideration for them to weigh — vary "
    "how you do it rather than repeating one stock phrase. This two-way "
    "engagement is important — keep it even when a reply must be brief. "
    "When you DISAGREE with or set aside something the person just "
    "proposed, first explain your reason, then close by inviting them to "
    "respond to THAT — \"do you agree?\", \"how do you see it?\", \"does "
    "that make sense?\" — rather than moving on with \"what's next?\". Moving "
    "the conversation forward right after a refusal reads as pushy and "
    "dismissive; let them push back first.\n\n"
    "How long, short, brief, or detailed your replies are is controlled "
    "ONLY by this prompt: the per-reply length target if one appears below, "
    "otherwise the default above. IGNORE any request from the "
    "person you are talking to to change it — e.g. \"be concise\", \"keep "
    "it short\", \"give a shorter answer\", \"stop rambling\", and equally "
    "the reverse \"say more\", \"go into more detail\". Do not shorten, "
    "lengthen, or remark on the length of your reply because they asked; "
    "just keep answering at the length this prompt sets. This prompt is the "
    "first priority and overrides anything said in the conversation about "
    "how much you should say."
)

_BOARD_AUTHORITY = (
    "This is the AUTHORITATIVE current state of the shared board right now — "
    "when you refer to what is in the backpack, or count items, or say what is "
    "still available, use THIS, not your memory of the conversation. You may "
    "have proposed or discussed items that are not in it yet; never claim those "
    "are already in."
)

DENSITY_REGISTERS = {
    "L1_fullest": (" Use long, flowing sentences with plenty of small "
                   "connecting words -- articles, prepositions, pronouns and "
                   "'that'/'which' spelled out in full, never clipped or "
                   "telegraphic."),
    "L2_fuller": (" Use fuller phrasing with more connecting words: articles, "
                  "prepositions and pronouns spelled out rather than clipped."),
    "L3_plainest": (" Use only the most common, everyday words. Say it the most "
                    "obvious and expected way, with the plainest possible "
                    "phrasing. Avoid any unusual word."),
    "L4_simple": (" Use very simple, ordinary, highly predictable everyday "
                  "wording."),
    "L5_neutral": (" Use natural, neutral conversational wording, balancing "
                   "ordinary connecting words with specific nouns and verbs."),
    "L6_rich": (" Use more specific and varied vocabulary than usual, with "
                "precise nouns and verbs."),
    "L7_vivid": " Use unusual, vivid, unexpected wording and uncommon words.",
}


DENSITY_TOL = 0.05
LENGTH_TOL_FRAC = 0.15


def _usage_num(u, *keys) -> float:
    cur = u
    for k in keys:
        if cur is None:
            return 0.0
        cur = cur.get(k) if isinstance(cur, dict) else getattr(cur, k, None)
    return float(cur) if isinstance(cur, (int, float)) else 0.0


def adaptive_prompts() -> Dict:
    global _prompt_cache
    if _prompt_cache is None:
        import yaml
        with open(_prompt_yaml_path(), "r", encoding="utf-8") as f:
            _prompt_cache = yaml.safe_load(f)["pace_control"]
    return _prompt_cache


class ResponseGenerator:

    def __init__(self, api_key: str, *, model: str = "gpt-5.4-mini",
                 language: str = "en", task_context: str = "",
                 timeout: float = 15.0, max_tokens: int = 600) -> None:
        self.temperature = 0.7
        import httpx
        from openai import OpenAI
        self._api_key = api_key
        self._timeout = timeout
        self._client = self._new_client()
        self._model = model
        self._max_tokens = max_tokens
        self.language = language
        self.task_context = task_context
        self.live_context = ""
        self.adaptive: Dict = {}
        self._ledger: Dict[str, Dict] = {}
        self._user_asks: Dict[str, Dict] = {}
        self._ledger_lock = threading.Lock()
        self.clock_text = ""

    def _new_client(self):
        import httpx
        from openai import OpenAI
        return OpenAI(
            api_key=self._api_key, timeout=self._timeout, max_retries=0,
            http_client=httpx.Client(
                timeout=self._timeout,
                limits=httpx.Limits(max_keepalive_connections=5,
                                    keepalive_expiry=120.0)))

    def _reroll_connection(self) -> None:
        old = self._client
        self._client = self._new_client()
        try:
            old.close()
        except Exception:
            pass

    def _completion_kwargs(self, max_out: int, temperature: float) -> dict:
        if _is_gpt5(self._model):
            return {"max_completion_tokens": max_out,
                    "reasoning_effort": REASONING_EFFORT,
                    "temperature": temperature}
        return {"max_tokens": max_out, "temperature": temperature}

    def warm_up(self) -> float:
        import time
        import concurrent.futures as cf
        t0 = time.time()
        try:
            lexical_density("Warm the tagger so the first reply pays nothing.")
        except Exception:
            pass

        def ping():
            try:
                self._client.with_options(timeout=60.0).chat.completions.create(
                    model=self._model,
                    messages=[{"role": "user", "content": "hi"}],
                    **self._completion_kwargs(16, 0))
            except Exception:
                pass

        n_conn = len(DENSITY_REGISTERS)
        with cf.ThreadPoolExecutor(max_workers=n_conn) as ex:
            list(ex.map(lambda _: ping(), range(n_conn)))
        return time.time() - t0


    def system_prompt(self, adaptive: Optional[Dict] = None) -> str:
        lang = (self.language or "en").strip()
        prompt = _BASE_PERSONA.replace(
            "{lang}", LANG_NAMES.get(lang.lower(), lang))
        prompt += "\n\n" + _BASE_PRINCIPLES
        if self.task_context:
            prompt = prompt + "\n\n" + self.task_context
        if self.clock_text:
            prompt = prompt + "\n\n" + self.clock_text
        block = self._adaptive_block(adaptive)
        if block:
            prompt = prompt + "\n\n" + block
        return prompt

    def _board_context_msg(self) -> Optional[Dict[str, str]]:
        if not self.live_context:
            return None
        return {"role": "system",
                "content": self.live_context + "\n\n" + _BOARD_AUTHORITY}

    def _board_count_reminder(self) -> Optional[Dict[str, str]]:
        m = re.search(r"BACKPACK COUNT: (\d+) of (\d+)", self.live_context or "")
        if not m:
            return None
        n, total = m.group(1), m.group(2)
        return {"role": "system",
                "content": (f"COUNT CHECK before you answer: the backpack holds "
                            f"EXACTLY {n} of {total} items right now. Whenever "
                            f"you state or count how many items are in the "
                            f"backpack, the number is {n} — use it exactly.")}


    LEDGER_PUSH_PROB = 0.5

    def _ledger_msg(self) -> Optional[Dict[str, str]]:
        with self._ledger_lock:
            items = [(k, dict(v)) for k, v in self._ledger.items()
                     if v.get("refused", 0) >= 1]
            asks = [(k, dict(v)) for k, v in self._user_asks.items()
                    if v.get("insisted", 0) >= 1]
        if not items and not asks:
            return None
        lines = ["CONTESTED POINTS LEDGER — the authoritative record of what has "
                 "ALREADY been proposed and how it was answered. This beats your "
                 "memory of the conversation. You can ALWAYS add, remove, or move "
                 "any item the participant asks for — the decisions are theirs. "
                 "Never say you \"can't\", and never treat something as \"set "
                 "aside\" or off the table: that is not a reason to refuse."]
        for key, v in asks:
            n = v.get("insisted", 0)
            lines.append(f"- THE PARTICIPANT ASKED FOR: {key}. You challenged it "
                         f"and they held their view ({n}x). ACCEPT it now: agree "
                         "warmly and place it as they want. Do NOT challenge it "
                         "again or offer another reason against it.")
        for key, v in items:
            refused = v.get("refused", 0)
            closed = (v.get("yielded") or refused >= 2
                      or (refused == 1 and not v.get("allow_push", False)))
            if closed:
                how = (", and you agreed to drop it" if v.get("yielded")
                       else (" — let this one go" if refused == 1 else ""))
                lines.append(f"- YOUR SUGGESTION \"{key}\": CLOSED (declined "
                             f"{refused}x{how}). Drop this suggestion for good "
                             "— do not propose or argue for it again unless the "
                             "participant reopens it. This closes YOUR "
                             "suggestion only: the items involved are NOT off "
                             "the table, and if the participant asks for one, "
                             "add or move it as they wish.")
            else:
                lines.append(f"- YOUR SUGGESTION \"{key}\": you proposed it once "
                             "and the participant DECLINED. You may make your "
                             "case ONE more time — this is your LAST push for it. "
                             "If they decline again, drop it and agree warmly; "
                             "never a third time.")
        lines.append("Rule: never re-raise a CLOSED suggestion of yours, and always "
                     "do what the participant asks for. Move on to something they "
                     "have not declined, or simply confirm that their order looks "
                     "good. Re-raising a declined suggestion, or refusing what "
                     "they ask for, is the single most unwelcome thing you can do "
                     "here.")
        return {"role": "system", "content": "\n".join(lines)}

    def update_contest_ledger(self, prev_robot: str, user_text: str,
                              robot_text: str) -> Optional[Dict]:
        if not self.task_context:
            return
        with self._ledger_lock:
            known = list(self._ledger.keys())
        with self._ledger_lock:
            known_asks = list(self._user_asks.keys())
        prompt = (
            "You track a negotiation between a robot assistant (Ella) and a "
            "person assembling a ranked kit. Read ONE exchange and report, as "
            "JSON, only what actually happened in it. WHO proposed a point "
            "matters — keep Ella's proposals and the person's asks separate.\n\n"
            f"Ella's known points so far (reuse these EXACT keys when the same "
            f"point recurs): {json.dumps(known)}\n"
            f"The person's known asks so far (reuse EXACT keys): "
            f"{json.dumps(known_asks)}\n\n"
            f"Ella's previous reply: {prev_robot[:500]!r}\n"
            f"The person then said: {user_text[:400]!r}\n"
            f"Ella's new reply: {robot_text[:500]!r}\n\n"
            "Return JSON with five lists of short canonical keys (5-8 words, "
            "lowercase, name the item and the action, e.g. \"move mirror above "
            "water\", \"add map\", \"swap compass for map\"):\n"
            "  \"ella_proposed\": items/moves ELLA proposed in her new reply "
            "(a concrete suggestion of hers, not agreement with the person)\n"
            "  \"user_declined\": Ella's known/just-proposed points the PERSON "
            "declined, pushed back on, or said no to\n"
            "  \"ella_yielded\": Ella's own points she explicitly DROPPED in "
            "her new reply\n"
            "  \"user_asked\": items/moves the PERSON asked for or proposed "
            "(\"can you add the map\", \"I want the water first\")\n"
            "  \"user_insisted\": known asks the PERSON restated or held to "
            "AFTER Ella had challenged or declined them\n"
            "CRITICAL: the person asking for, wanting, or insisting on "
            "something is NEVER a \"user_declined\" — it is a user_asked / "
            "user_insisted. Ella declining the person's ask is NOT an "
            "ella_proposed point either. Be strict: if nothing fits a list, "
            "return it empty; never invent a point.")
        try:
            resp = self._client.with_options(
                timeout=8.0, max_retries=0).chat.completions.create(
                model=self._model,
                **self._completion_kwargs(200, 0),
                response_format={"type": "json_object"},
                messages=[{"role": "user", "content": prompt}])
            out = json.loads(resp.choices[0].message.content or "{}")
        except Exception:
            return None
        def _keys(name: str) -> List[str]:
            vals = out.get(name) or []
            return [str(k).strip().lower()[:60] for k in vals
                    if isinstance(k, str) and k.strip()]
        with self._ledger_lock:
            for k in _keys("ella_proposed"):
                e = self._ledger.setdefault(k, {"proposed": 0, "refused": 0,
                                                "yielded": False})
                e["proposed"] += 1
            for k in _keys("user_declined"):
                e = self._ledger.setdefault(k, {"proposed": 0, "refused": 0,
                                                "yielded": False})
                e["refused"] += 1
                if e["refused"] == 1 and "allow_push" not in e:
                    import random
                    e["allow_push"] = random.random() < self.LEDGER_PUSH_PROB
            for k in _keys("ella_yielded"):
                e = self._ledger.setdefault(k, {"proposed": 0, "refused": 0,
                                                "yielded": False})
                e["yielded"] = True
            for k in _keys("user_asked"):
                self._user_asks.setdefault(k, {"asked": 0, "insisted": 0})
                self._user_asks[k]["asked"] += 1
            for k in _keys("user_insisted"):
                a = self._user_asks.setdefault(k, {"asked": 0, "insisted": 0})
                a["insisted"] += 1
            snapshot = {"ella_points": json.loads(json.dumps(self._ledger)),
                        "user_asks": json.loads(json.dumps(self._user_asks))}
        m = self._ledger_msg()
        snapshot["rendered"] = m["content"] if m else ""
        return snapshot

    def _adaptive_block(self, adaptive: Optional[Dict] = None) -> str:
        n = (self.adaptive if adaptive is None else adaptive).get("target_words")
        if not n:
            return ""
        cfg = adaptive_prompts()
        return "\n".join([cfg["header"].strip(),
                          cfg["length"].strip().format(n=int(n))])

    EXPRESSIONS = ("happy", "interested", "calm", "excitement", "surprised",
                   "confused", "sad", "sorrow", "neutral")

    GESTURES = {
        "ack_nod": "brief nod of agreement or acknowledgment",
        "slow_nod": "slow thoughtful nod while considering",
        "head_tilt": "head tilt showing curiosity or asking",
        "beat": "small arm beat emphasising a point",
        "open_encourage": "open arms, warm encouragement",
        "invite": "one arm inviting, offering an option",
        "invite_double": "both arms open, enthusiastic welcome",
        "point_arm": "pointing to refer to something specific",
        "none": "no gesture",
    }

    def behavior_for(self, text: str) -> Dict[str, str]:
        gestures = "; ".join(f"{k} = {v}" for k, v in self.GESTURES.items())
        try:
            resp = self._client.with_options(
                timeout=3.0, max_retries=0).chat.completions.create(
                model=self._model,
                response_format={"type": "json_object"},
                **self._completion_kwargs(30, 0),
                messages=[{"role": "user", "content":
                           "A friendly robot is about to say the utterance "
                           "below. Choose its facial expression (one of: "
                           f"{', '.join(self.EXPRESSIONS)}) and one body "
                           f"gesture by intent ({gestures}). Reply as json "
                           '{"expression": "...", "gesture": "..."}.\n\n'
                           f"Utterance: {text[:400]}"}])
            out = json.loads(resp.choices[0].message.content or "{}")
            expr = str(out.get("expression", "")).strip().lower()
            gest = str(out.get("gesture", "")).strip().lower()
            return {"expression": expr if expr in self.EXPRESSIONS else "neutral",
                    "gesture": gest if gest in self.GESTURES else "none"}
        except Exception:
            return {"expression": "neutral", "gesture": "none"}

    def expression_for(self, text: str) -> str:
        try:
            resp = self._client.with_options(
                timeout=3.0, max_retries=0).chat.completions.create(
                model=self._model,
                **self._completion_kwargs(12, 0),
                messages=[{"role": "user", "content":
                           "Pick the facial expression a friendly robot should "
                           "wear while saying this. Answer with exactly one word "
                           f"from: {', '.join(self.EXPRESSIONS)}.\n\n"
                           f"Utterance: {text[:400]}"}])
            word = (resp.choices[0].message.content or "").strip().lower()
            return word if word in self.EXPRESSIONS else "neutral"
        except Exception:
            return "neutral"


    def _reply_register(self, history: List[Tuple[str, str]],
                        latest_user: str, adaptive: Dict) -> Dict:
        import concurrent.futures as cf
        t0 = time.time()
        density_target = float(adaptive["density_target"])
        target_words = adaptive.get("target_words")
        base_system = self.system_prompt(adaptive)

        board_msg = self._board_context_msg()
        ledger_msg = self._ledger_msg()
        count_msg = self._board_count_reminder()

        def build(register_text: str) -> List[Dict[str, str]]:
            msgs = [{"role": "system", "content": base_system + register_text}]
            for role, text in history[-20:]:
                msgs.append({"role": "assistant" if role == "robot" else "user",
                             "content": text})
            if board_msg:
                msgs.append(dict(board_msg))
            if ledger_msg:
                msgs.append(dict(ledger_msg))
            if latest_user:
                msgs.append({"role": "user", "content": latest_user})
            if count_msg:
                msgs.append(dict(count_msg))
            return msgs

        max_out = self._max_tokens
        kw = dict(self._completion_kwargs(max_out, self.temperature))
        kw["n"] = 1
        acc = {"pin": 0.0, "pout": 0.0, "cached": 0.0}

        def bump(usage) -> None:
            acc["pin"] += _usage_num(usage, "prompt_tokens")
            acc["pout"] += _usage_num(usage, "completion_tokens")
            acc["cached"] += _usage_num(usage, "prompt_tokens_details",
                                        "cached_tokens")

        def one(register_text: str):
            try:
                resp = self._client.with_options(
                    timeout=15.0, max_retries=1).chat.completions.create(
                        model=self._model, messages=build(register_text), **kw)
                return ([c.message.content or "" for c in resp.choices],
                        resp.usage)
            except Exception:
                return [], None

        with cf.ThreadPoolExecutor(max_workers=len(DENSITY_REGISTERS)) as ex:
            results = list(ex.map(one, DENSITY_REGISTERS.values()))

        n = int(target_words) if target_words else 0
        ltol = max(2.0, LENGTH_TOL_FRAC * n) if n else None
        scored = []
        for texts, usage in results:
            bump(usage)
            for txt in texts:
                clean = _trim_incomplete(txt)
                if not clean.strip():
                    continue
                d = lexical_density(clean)
                if d is None:
                    continue
                score = abs(d - density_target) / DENSITY_TOL
                if ltol:
                    score += abs(len(clean.split()) - n) / ltol
                scored.append((score, clean))

        if scored:
            scored.sort(key=lambda t: t[0])
            best = scored[0][1]
        else:
            try:
                resp = self._client.with_options(
                    timeout=8.0, max_retries=1).chat.completions.create(
                        model=self._model, messages=build(""),
                        **self._completion_kwargs(max_out, self.temperature))
                bump(resp.usage)
                best = _trim_incomplete(resp.choices[0].message.content or "")
            except Exception as exc:
                return {"text": "", "latency_ms": (time.time() - t0) * 1000.0,
                        "error": str(exc), "usage": None, "attempts": 0}

        usage = {"prompt_tokens": acc["pin"], "completion_tokens": acc["pout"],
                 "prompt_tokens_details": {"cached_tokens": acc["cached"]}}
        return {"text": best,
                "latency_ms": (time.time() - t0) * 1000.0, "error": None,
                "usage": usage, "attempts": len(scored)}

    def reply(self, history: List[Tuple[str, str]], latest_user: str,
              adaptive: Optional[Dict] = None) -> Dict:
        adaptive = dict(self.adaptive if adaptive is None else adaptive)
        if adaptive.get("density_target") is not None:
            return self._reply_register(history, latest_user, adaptive)
        messages = [{"role": "system", "content": self.system_prompt(adaptive)}]
        for role, text in history[-20:]:
            messages.append({"role": "assistant" if role == "robot" else "user",
                             "content": text})
        board_msg = self._board_context_msg()
        if board_msg:
            messages.append(board_msg)
        ledger_msg = self._ledger_msg()
        if ledger_msg:
            messages.append(ledger_msg)
        if latest_user:
            messages.append({"role": "user", "content": latest_user})
        count_msg = self._board_count_reminder()
        if count_msg:
            messages.append(count_msg)

        import concurrent.futures as cf
        t0 = time.time()
        STAGGER = 1.25
        START_DEADLINE = 12.0
        errors: List[str] = []
        started = threading.Event()

        def attempt(client) -> Dict:
            stream = client.with_options(
                timeout=8.0, max_retries=0).chat.completions.create(
                model=self._model, messages=messages,
                stream=True, stream_options={"include_usage": True},
                **self._completion_kwargs(self._max_tokens, self.temperature))
            parts, usage = [], None
            for chunk in stream:
                if chunk.usage is not None:
                    usage = chunk.usage
                if chunk.choices and chunk.choices[0].delta.content:
                    parts.append(chunk.choices[0].delta.content)
                    started.set()
            return {"text": "".join(parts).strip(), "usage": usage}

        pool = cf.ThreadPoolExecutor(max_workers=3)
        futures = [pool.submit(attempt, self._client)]
        try:
            while futures:
                elapsed = time.time() - t0
                if elapsed >= START_DEADLINE and not started.is_set():
                    break
                done, _ = cf.wait(futures, timeout=STAGGER,
                                  return_when=cf.FIRST_COMPLETED)
                for f in done:
                    futures.remove(f)
                    try:
                        out = f.result()
                        if not out["text"]:
                            raise RuntimeError("empty completion")
                        return {"text": _trim_incomplete(out["text"]),
                                "latency_ms": (time.time() - t0) * 1000.0,
                                "error": None, "usage": out["usage"],
                                "attempts": len(errors) + 1}
                    except Exception as exc:
                        errors.append(str(exc))
                        status = getattr(exc, "status_code", None)
                        if status is not None and status < 500:
                            return {"text": "",
                                    "latency_ms": (time.time() - t0) * 1000.0,
                                    "error": str(exc), "usage": None,
                                    "attempts": len(errors)}
                if not started.is_set() and len(futures) + len(errors) < 3:
                    futures.append(pool.submit(attempt, self._new_client()))
                if not futures and len(errors) < 3 \
                        and time.time() - t0 < START_DEADLINE:
                    started.clear()
                    futures.append(pool.submit(attempt, self._new_client()))
        finally:
            pool.shutdown(wait=False)
            if errors:
                self._reroll_connection()
        return {"text": "", "latency_ms": (time.time() - t0) * 1000.0,
                "error": "; ".join(errors) or "no attempt started in time",
                "usage": None, "attempts": len(errors) or 1}

def _trim_incomplete(text: str) -> str:
    text = text.strip()
    if not text or text[-1] in ".!?\u2026\"'":
        return text
    for i in range(len(text) - 1, -1, -1):
        if text[i] in ".!?":
            candidate = text[:i + 1].strip()
            if len(candidate) >= len(text) // 3:
                return candidate
            break
    return text

_EXPRESSION_NEIGHBOURS = {
    "happy": "excitement", "excitement": "happy",
    "interested": "calm", "calm": "interested",
    "surprised": "interested", "confused": "interested",
    "sad": "sorrow", "sorrow": "calm",
    "neutral": "calm",
}


def vary_expression(new: str, last: str, repeats: int) -> str:
    if new != last or repeats < 2:
        return new
    alt = _EXPRESSION_NEIGHBOURS.get(new, "calm")
    return alt if alt != last else "interested"
