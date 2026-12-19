from __future__ import annotations

import json
import threading
import time
from typing import Any, Callable, Optional

import requests

SCOPES = ["https://www.googleapis.com/auth/firebase.database",
          "https://www.googleapis.com/auth/userinfo.email"]


class FirebaseREST:
    def __init__(self, db_url: str, sa_path: str) -> None:
        from google.oauth2 import service_account
        self._db = db_url.rstrip("/")
        self._creds = service_account.Credentials.from_service_account_file(
            sa_path, scopes=SCOPES)
        self._lock = threading.Lock()

    def _token(self) -> str:
        with self._lock:
            if not self._creds.valid or (
                    self._creds.expiry is not None
                    and self._creds.expiry.timestamp() - time.time() < 120):
                import google.auth.transport.requests
                self._creds.refresh(google.auth.transport.requests.Request())
            return self._creds.token

    def _url(self, path: str) -> str:
        return f"{self._db}/{path.strip('/')}.json"

    def get(self, path: str, timeout: float = 10.0) -> Any:
        r = requests.get(self._url(path),
                         params={"access_token": self._token()}, timeout=timeout)
        r.raise_for_status()
        return r.json()

    def put(self, path: str, value: Any, timeout: float = 10.0) -> None:
        r = requests.put(self._url(path), params={"access_token": self._token()},
                         json=value, timeout=timeout)
        r.raise_for_status()

    def patch(self, path: str, value: Any, timeout: float = 10.0) -> None:
        r = requests.patch(self._url(path), params={"access_token": self._token()},
                           json=value, timeout=timeout)
        r.raise_for_status()

    def listen(self, path: str, on_change: Callable[[Any], None],
               stop: threading.Event,
               on_error: Optional[Callable[[str], None]] = None) -> None:
        doc: Any = None

        def apply(rel: str, data: Any, merge: bool) -> None:
            nonlocal doc
            keys = [k for k in rel.split("/") if k]
            if not keys:
                if merge and isinstance(doc, dict) and isinstance(data, dict):
                    doc.update(data)
                else:
                    doc = data
                return
            if not isinstance(doc, dict):
                doc = {}
            node = doc
            for k in keys[:-1]:
                if not isinstance(node.get(k), dict):
                    node[k] = {}
                node = node[k]
            last = keys[-1]
            if merge and isinstance(node.get(last), dict) and isinstance(data, dict):
                node[last].update(data)
            elif data is None:
                node.pop(last, None)
            else:
                node[last] = data

        import http.client
        from urllib.parse import urlsplit

        backoff = 1.0
        while not stop.is_set():
            conn = None
            try:
                parts = urlsplit(self._url(path))
                target = f"{parts.path}?access_token={self._token()}"
                host = parts.netloc
                for _hop in range(3):
                    conn = http.client.HTTPSConnection(host, timeout=45)
                    conn.request("GET", target,
                                 headers={"Accept": "text/event-stream"})
                    resp = conn.getresponse()
                    if resp.status in (301, 302, 307):
                        loc = urlsplit(resp.getheader("Location", ""))
                        host = loc.netloc or host
                        target = loc.path + ("?" + loc.query if loc.query else "")
                        conn.close()
                        continue
                    break
                if resp.status != 200:
                    raise RuntimeError(f"SSE HTTP {resp.status}")
                backoff = 1.0
                event = ""
                while not stop.is_set():
                    raw = resp.readline().decode("utf-8", "replace").rstrip("\n")
                    if raw == "" and resp.isclosed():
                        break
                    if raw.startswith("event:"):
                        event = raw[6:].strip()
                    elif raw.startswith("data:"):
                        payload = raw[5:].strip()
                        if event in ("put", "patch") and payload and payload != "null":
                            msg = json.loads(payload)
                            base = msg.get("path", "/")
                            data = msg.get("data")
                            if event == "patch" and isinstance(data, dict):
                                for k, v in data.items():
                                    apply(base.rstrip("/") + "/" + k, v,
                                          merge=False)
                            else:
                                apply(base, data, merge=False)
                            on_change(doc)
                        elif event in ("cancel", "auth_revoked"):
                            break
            except Exception as exc:
                if on_error:
                    on_error(f"{type(exc).__name__}: {exc}")
            finally:
                try:
                    if conn is not None:
                        conn.close()
                except Exception:
                    pass
            if not stop.is_set():
                stop.wait(backoff)
                backoff = min(backoff * 2, 15.0)


SERVER_TS = {".sv": "timestamp"}
