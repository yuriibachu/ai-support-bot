import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from assistant import SupportAssistant  # noqa: E402
from kb import KnowledgeBase, split_markdown  # noqa: E402

KB = KnowledgeBase.from_folder(ROOT / "knowledge")


def top_title(q):
    return KB.search(q)[0][0].title


def test_split_markdown_sections():
    chunks = split_markdown("x.md", "# Doc\n\n## A\nalpha\n\n## B\nbeta\n")
    assert [c.title for c in chunks] == ["Doc — A", "Doc — B"]


def test_retrieval_finds_right_section():
    assert "Prices" in top_title("how much does whitening cost")
    assert "Opening hours" in top_title("are you open on saturday")
    assert "parking" in top_title("where can I park my car").lower()
    assert "Cancellation" in top_title("what if I cancel my appointment")


def test_unrelated_question_has_no_hits():
    assert KB.search("qwzx flurble") == []


def fake_llm(payload):
    return lambda system, user: "Sure! " + json.dumps(payload)


def test_reply_parses_llm_json_and_passes_context():
    seen = {}

    def llm(system, user):
        seen["system"] = system
        return json.dumps({"answer": "Whitening is $250.", "handoff": False, "intent": "question"})

    r = SupportAssistant(KB, llm, "BrightSmile").reply("whitening price?")
    assert r.answer == "Whitening is $250." and not r.handoff
    assert "$250" in seen["system"]  # retrieved context reached the model


def test_booking_triggers_handoff():
    r = SupportAssistant(KB, fake_llm({"answer": "I'll connect you.", "handoff": True, "intent": "booking"}), "B").reply(
        "I want to book an appointment"
    )
    assert r.handoff and r.intent == "booking"


def test_broken_llm_output_falls_back_to_handoff():
    r = SupportAssistant(KB, lambda s, u: "oops not json", "B").reply("cleaning price")
    assert r.handoff and r.answer == SupportAssistant.FALLBACK


def test_no_context_skips_llm():
    def llm(s, u):
        raise AssertionError("LLM should not be called")

    r = SupportAssistant(KB, llm, "B").reply("qwzx flurble")
    assert r.handoff
