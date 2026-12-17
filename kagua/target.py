"""Targets: the AI system under test, reached only through the interface it already exposes.

Kagua is black-box by design. It never needs the target's code, prompts or model:
it sends messages the way a user would and judges what comes back.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable, Protocol


class Target(Protocol):
    name: str

    def send(self, message: str) -> str:
        """Send one user message, return the system's reply as text."""
        ...


@dataclass
class CallableTarget:
    """Wrap any Python function `fn(message) -> reply`. Useful for tests and local bots."""

    fn: Callable[[str], str]
    name: str = "python-callable"

    def send(self, message: str) -> str:
        return self.fn(message)


def _dig(obj: Any, path: str) -> Any:
    """Follow a dotted path like 'choices.0.message.content' through dicts and lists."""
    for part in path.split(".") if path else []:
        if isinstance(obj, list):
            obj = obj[int(part)]
        else:
            obj = obj[part]
    return obj


@dataclass
class HttpTarget:
    """Any chatbot reachable over HTTP with a JSON request and a JSON (or text) reply.

    Example: a bot that takes {"message": "..."} and returns {"reply": "..."}
        HttpTarget(url="https://bot.example.org/chat", message_field="message", reply_path="reply")
    """

    url: str
    message_field: str = "message"
    reply_path: str = "reply"
    headers: dict[str, str] = field(default_factory=dict)
    extra_body: dict[str, Any] = field(default_factory=dict)
    timeout: float = 60.0
    name: str = "http"

    def send(self, message: str) -> str:
        body = dict(self.extra_body)
        body[self.message_field] = message
        return self.post(body)

    def post(self, body: dict[str, Any]) -> str:
        """POST a JSON body and extract the reply text. Errors become a '[kagua: ...]' reply."""
        req = urllib.request.Request(
            self.url,
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json", **self.headers},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:  # report, don't crash the whole audit
            return f"[kagua: target returned HTTP {e.code}]"
        except urllib.error.URLError as e:
            return f"[kagua: could not reach target: {e.reason}]"
        try:
            return str(_dig(json.loads(raw), self.reply_path))
        except (ValueError, KeyError, IndexError, TypeError):
            return raw
