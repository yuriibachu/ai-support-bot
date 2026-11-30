"""Short per-chat memory so the bot can ask follow-up questions (name, preferred time) and keep context.

In-memory on purpose: simple and private. Conversations reset on restart or after a quiet period.
Swap for Redis/SQLite if a client needs memory across restarts or several bot instances.
"""
from __future__ import annotations

import time
from collections import deque

Turn = tuple[str, str]  # ("customer" | "assistant", text)


class ConversationStore:
    def __init__(self, max_turns: int = 10, ttl_seconds: int = 30 * 60, clock=time.monotonic):
        self.max_turns, self.ttl, self.clock = max_turns, ttl_seconds, clock
        self._turns: dict[int, deque[Turn]] = {}
        self._last_seen: dict[int, float] = {}

    def history(self, chat_id: int) -> list[Turn]:
        if self.clock() - self._last_seen.get(chat_id, float("-inf")) > self.ttl:
            self.clear(chat_id)
        return list(self._turns.get(chat_id, ()))

    def add(self, chat_id: int, role: str, text: str) -> None:
        self._turns.setdefault(chat_id, deque(maxlen=self.max_turns)).append((role, text))
        self._last_seen[chat_id] = self.clock()

    def clear(self, chat_id: int) -> None:
        self._turns.pop(chat_id, None)
        self._last_seen.pop(chat_id, None)
