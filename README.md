# AI Customer Support Bot for Telegram

![cover](docs/cover.png)

A Telegram assistant that answers customer questions **from your company's own documents** and hands
off bookings, complaints and unknown questions to a human — instantly, in the customer's language.

Built as a template for small businesses: clinics, salons, agencies, online shops.

## What it does
- **Answers from your knowledge base** — drop Markdown files (services, prices, FAQ, policies) into `knowledge/`.
- **Doesn't make things up** — the model only sees retrieved sections and is told to escalate if the answer isn't there.
- **Collects complete bookings** — asks for the customer's name and preferred time, then sends the team a ready-to-act lead:
  ```
  🔔 New booking — @anna_k
  Name: Anna
  Service: teeth whitening
  Preferred time: Saturday 10:00
  ```
- **Remembers the conversation** — short per-chat memory, so follow-ups like "and how much is it?" keep their topic. Resets after 30 minutes of silence or on /start.
- **Escalates the rest** — complaints, "talk to a human" and questions outside the docs go straight to the admin chat.
- **Fails safe** — if the AI call fails or returns garbage, the customer still gets a polite reply and the team gets notified.
- **Multilingual** — replies in whatever language the customer writes in; small knowledge bases are passed to the model whole, so questions in other languages still find the answer.

## Real conversations
Screenshots from the running demo bot (Groq free tier, `openai/gpt-oss-120b`). Only setup commands
are cropped out and the tester's Telegram handle is blurred.

**Booking:** the bot asks for name and time, rejects a time outside opening hours, then hands off.

![Booking conversation](docs/booking.png)

**What the team receives** in its Telegram group:

![Lead in the team chat](docs/lead.png)

**Questions:** a Ukrainian question answered from English docs, and an out-of-scope question
(tattoos) handed to a human instead of a made-up answer.

![Q&A conversation](docs/demo.png)

Live demo: [@yb_ai_demo_bot](https://t.me/yb_ai_demo_bot) — available on request (runs on the author's machine, not 24/7).

## Architecture
```
Telegram ──► bot.py ──► assistant.py ──► kb.py (TF-IDF retrieval over knowledge/*.md)
               │
               └──► conversation.py (per-chat memory, 30-min expiry)
                             │
                             └──► LLM (Groq free tier or Claude; set LLM_PROVIDER)
                             └──► hand-off → admin Telegram chat
```
`assistant.py` has no Telegram code, so the same brain plugs into WhatsApp, a website widget or email.

## Run it
```bash
cp .env.example .env        # bot token, admin chat id, and a Groq (free) or Anthropic key
pip install -r requirements.txt
python bot.py
# or
docker build -t support-bot . && docker run --env-file .env support-bot
```

Tip: send `/myid` to your bot to get the chat ID for `ADMIN_CHAT_ID`.

## Tests
```bash
pip install pytest && pytest -q
```
Tests cover retrieval quality, hand-off logic and the fail-safe path, using a fake LLM (no API key needed).

## Customising for a client
1. Replace `knowledge/*.md` with the client's docs (one `## ` section per topic works best).
2. Set `COMPANY_NAME` and `ADMIN_CHAT_ID`.
3. Optional: log leads to Google Sheets / a CRM, add appointment slots, switch retrieval to a vector DB for large doc sets.
