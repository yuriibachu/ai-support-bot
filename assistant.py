"""Answer logic: retrieve context, ask the LLM, decide when to hand off to a human.

Kept free of Telegram code so the same assistant can sit behind WhatsApp, a website widget or email.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Callable

from kb import KnowledgeBase

SYSTEM_PROMPT = """You are the customer support assistant for {company}.
Answer ONLY from the context below. Never invent prices, services or policies.
Be brief and friendly. Reply in the customer's language.

Bookings: collect the customer's NAME and PREFERRED DAY/TIME (and the service, if unclear).
If something is missing, ask for it in one short question and keep handoff=false.
Check the requested day/time against the opening hours in the context. If the business is closed
then, say so, give the opening hours for that day and ask for another time (handoff=false).
Once you have name and a time within opening hours, tell them a team member will confirm,
and set handoff=true.

Set handoff=true immediately when: the answer is not in the context, the customer is unhappy,
or asks for a human.

Return ONLY JSON:
{{"answer": "<reply to customer>", "handoff": true|false,
  "intent": "question|booking|complaint|other",
  "lead": {{"name": "", "service": "", "preferred_time": "", "notes": ""}}}}
Fill "lead" with whatever the customer has told you so far in this conversation.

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
    lead: dict[str, str] = field(default_factory=dict)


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

    def reply(self, message: str, history: list[tuple[str, str]] | None = None) -> Reply:
        history = history or []
        # Search with recent customer messages too, so "and how much is it?" keeps its topic.
        recent = [t for role, t in history if role == "customer"][-2:]
        if self.kb.is_small():
            # A small knowledge base fits in the prompt whole. That avoids keyword-search misses
            # (other languages, slang) and lets the model cross-check facts, e.g. a requested
            # booking time against opening hours that a narrow search would leave out.
            hits = [(c, 1.0) for c in self.kb.chunks]
        else:
            hits = self.kb.search(" ".join([*recent, message]))
        sources = [c.title for c, _ in hits]
        if not hits:
            return Reply(self.FALLBACK, handoff=True, intent="other", sources=[])
        context = "\n\n".join(f"[{c.title}]\n{c.text}" for c, _ in hits)
        system = SYSTEM_PROMPT.format(company=self.company, context=context)
        try:
            data = parse_llm_json(self.llm(system, format_conversation(history, message)))
            lead = data.get("lead") if isinstance(data.get("lead"), dict) else {}
            return Reply(
                answer=str(data.get("answer") or self.FALLBACK),
                handoff=bool(data.get("handoff", False)),
                intent=str(data.get("intent", "other")),
                sources=sources,
                lead={k: str(v).strip() for k, v in lead.items() if v and str(v).strip()},
            )
        except Exception:
            # Never leave a customer without a reply because the model returned something odd.
            return Reply(self.FALLBACK, handoff=True, intent="other", sources=sources)


def format_conversation(history: list[tuple[str, str]], message: str) -> str:
    if not history:
        return message
    lines = [f"{'Customer' if role == 'customer' else 'Assistant'}: {text}" for role, text in history]
    return "Conversation so far:\n" + "\n".join(lines) + f"\n\nCustomer's new message: {message}"


def format_handoff(reply: Reply, who: str, message: str) -> str:
    """Admin notification: a ready-to-act lead, not just the last message."""
    labels = {"name": "Name", "service": "Service", "preferred_time": "Preferred time", "notes": "Notes"}
    lines = [f"🔔 New {reply.intent} — {who}"]
    lines += [f"{label}: {reply.lead[k]}" for k, label in labels.items() if reply.lead.get(k)]
    lines.append(f"Last message: {message}")
    return "\n".join(lines)
