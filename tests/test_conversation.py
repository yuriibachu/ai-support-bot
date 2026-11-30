import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from assistant import Reply, SupportAssistant, format_conversation, format_handoff  # noqa: E402
from conversation import ConversationStore  # noqa: E402
from kb import KnowledgeBase  # noqa: E402

KB = KnowledgeBase.from_folder(ROOT / "knowledge")


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def test_store_keeps_recent_turns_per_chat():
    s = ConversationStore(max_turns=3)
    for i in range(5):
        s.add(1, "customer", f"m{i}")
    s.add(2, "customer", "other chat")
    assert [t for _, t in s.history(1)] == ["m2", "m3", "m4"]
    assert s.history(2) == [("customer", "other chat")]


def test_store_forgets_after_quiet_period():
    clock = Clock()
    s = ConversationStore(ttl_seconds=60, clock=clock)
    s.add(1, "customer", "hi")
    clock.t = 30
    assert s.history(1)
    clock.t = 200
    assert s.history(1) == []


def test_history_reaches_model_and_lead_is_parsed():
    seen = {}

    def llm(system, user):
        seen["user"] = user
        return json.dumps({"answer": "Thanks Anna, the team will confirm Saturday 10:00.", "handoff": True,
                           "intent": "booking",
                           "lead": {"name": "Anna", "service": "whitening", "preferred_time": "Saturday 10:00",
                                    "notes": ""}})

    history = [("customer", "I want whitening on Saturday"), ("assistant", "Sure! What's your name and time?")]
    r = SupportAssistant(KB, llm, "B").reply("Anna, 10am", history)
    assert "I want whitening on Saturday" in seen["user"] and "Anna, 10am" in seen["user"]
    assert r.handoff and r.lead == {"name": "Anna", "service": "whitening", "preferred_time": "Saturday 10:00"}


def test_follow_up_question_keeps_topic_for_search():
    seen = {}

    def llm(system, user):
        seen["system"] = system
        return json.dumps({"answer": "It's $250.", "handoff": False, "intent": "question"})

    SupportAssistant(KB, llm, "B").reply("and how much is it?", [("customer", "tell me about teeth whitening")])
    assert "$250" in seen["system"]


def test_bad_lead_type_is_ignored():
    llm = lambda s, u: json.dumps({"answer": "ok", "handoff": False, "intent": "question", "lead": "Anna"})
    assert SupportAssistant(KB, llm, "B").reply("price of cleaning").lead == {}


def test_format_conversation_and_handoff():
    assert format_conversation([], "hi") == "hi"
    text = format_conversation([("customer", "a"), ("assistant", "b")], "c")
    assert "Customer: a" in text and "Assistant: b" in text and text.endswith("Customer's new message: c")

    reply = Reply("ok", True, "booking", [], {"name": "Anna", "preferred_time": "Sat 10:00"})
    msg = format_handoff(reply, "@anna_k", "Anna, 10am")
    assert msg.splitlines() == ["🔔 New booking — @anna_k", "Name: Anna", "Preferred time: Sat 10:00",
                                "Last message: Anna, 10am"]
