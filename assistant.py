"""Answer logic: retrieve context, ask the LLM, decide when to hand off to a human.

Kept free of Telegram code so the same assistant can sit behind WhatsApp, a website widget or email.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Callable

from kb import KnowledgeBase

SYSTEM_PROMPT = """You are the customer support assistant for {company}.
Answer ONLY from the context below. If the context does not contain the answer, say you will
connect the customer with a team member. Be brief and friendly. Reply in the customer's language.

Return JSON: {{"answer": "<reply to customer>", "handoff": true|false, "intent": "question|booking|complaint|other"}}
Set handoff=true when: the answer is not in the context, the customer wants to book or buy,
the customer is unhappy, or asks for a human.

Context:
{context}"""

# An LLM is any function (system_prompt, user_message) -> raw text. Makes testing and swapping providers easy.
LLM = Callable[[str, str], str]


@dataclass
class Reply:
    answer: str
    handoff: bool
    intent: str
    sources: list[str]


def anthropic_llm(model: str | None = None) -> LLM:
    import anthropic

    client = anthropic.Anthropic()
    model = model or (os.getenv("LLM_MODEL") or "claude-haiku-4-5")

    def call(system: str, user: str) -> str:
        msg = client.messages.create(
            model=model, max_tokens=500, system=system,
            messages=[{"role": "user", "content": user}],
        )
        return msg.content[0].text

    return call


def groq_llm(model: str | None = None, client=None) -> LLM:
    """Groq's OpenAI-compatible API. Free tier, no card: good for demos (console.groq.com)."""
    import httpx

    client = client or httpx.Client(timeout=30)
    model = model or (os.getenv("LLM_MODEL") or "openai/gpt-oss-120b")
    key = os.environ["GROQ_API_KEY"]

    def call(system: str, user: str) -> str:
        r = client.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {key}"},
            json={"model": model, "max_tokens": 500, "temperature": 0.2,
                  "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]},
        )
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]

    return call


def llm_from_env() -> LLM:
    provider = os.getenv("LLM_PROVIDER", "groq").lower()
    if provider == "anthropic":
        return anthropic_llm()
    if provider == "groq":
        return groq_llm()
    raise ValueError(f"unknown LLM_PROVIDER {provider!r} (use 'groq' or 'anthropic')")


def parse_llm_json(raw: str) -> dict:
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("no JSON in LLM output")
    return json.loads(raw[start : end + 1])


class SupportAssistant:
    FALLBACK = "Thanks for your message! A team member will get back to you shortly."

    def __init__(self, kb: KnowledgeBase, llm: LLM, company: str):
        self.kb, self.llm, self.company = kb, llm, company

    def reply(self, message: str) -> Reply:
        hits = self.kb.search(message)
        if not hits and self.kb.is_small():
            # Keyword search can miss (other languages, slang). A small knowledge base fits in the
            # prompt whole, so let the model decide instead of giving up.
            hits = [(c, 0.0) for c in self.kb.chunks]
        sources = [c.title for c, _ in hits]
        if not hits:
            return Reply(self.FALLBACK, handoff=True, intent="other", sources=[])
        context = "\n\n".join(f"[{c.title}]\n{c.text}" for c, _ in hits)
        system = SYSTEM_PROMPT.format(company=self.company, context=context)
        try:
            data = parse_llm_json(self.llm(system, message))
            return Reply(
                answer=str(data.get("answer") or self.FALLBACK),
                handoff=bool(data.get("handoff", False)),
                intent=str(data.get("intent", "other")),
                sources=sources,
            )
        except Exception:
            # Never leave a customer without a reply because the model returned something odd.
            return Reply(self.FALLBACK, handoff=True, intent="other", sources=sources)
