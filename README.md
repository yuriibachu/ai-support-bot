# AI Customer Support Bot for Telegram

![cover](docs/cover.png)

A Telegram assistant that answers customer questions **from your company's own documents** and hands
off bookings, complaints and unknown questions to a human — instantly, in the customer's language.

Built as a template for small businesses: clinics, salons, agencies, online shops.

## What it does
- **Answers from your knowledge base** — drop Markdown files (services, prices, FAQ, policies) into `knowledge/`.
- **Doesn't make things up** — the model only sees retrieved sections and is told to escalate if the answer isn't there.
- **Captures leads** — booking requests, complaints and "talk to a human" go straight to an admin chat with the customer's handle.
- **Fails safe** — if the AI call fails or returns garbage, the customer still gets a polite reply and the team gets notified.
- **Multilingual** — replies in whatever language the customer writes in; small knowledge bases are passed to the model whole, so questions in other languages still find the answer.

## Real conversation
Screenshot from the running demo bot (only the setup commands are cropped out) (Groq free tier, `openai/gpt-oss-120b`):

![Real conversation with the demo bot](docs/demo.png)

- A Ukrainian question answered correctly from English docs.
- A booking request recognised and handed off to the team.
- An out-of-scope question (tattoos): no made-up answer, handed to a human.

Live demo: [@yb_ai_demo_bot](https://t.me/yb_ai_demo_bot) — available on request (runs on the author's machine, not 24/7).

## Architecture
```
Telegram ──► bot.py ──► assistant.py ──► kb.py (TF-IDF retrieval over knowledge/*.md)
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
