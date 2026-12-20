# ai-lead-ticket-triage

![tests](https://github.com/Blackdevil7483/ai-lead-ticket-triage/actions/workflows/tests.yml/badge.svg)

**Problem:** contact forms and shared inboxes mix sales leads, bug reports, angry customers and spam in one pile, and someone has to read every message before anything happens.
**Input:** raw messages (subject, sender, body) as JSON, or a POST from a web form / n8n / Zapier.
**Output:** a category, a priority, the sender's details as structured JSON, a one-line summary and a ready-to-edit English reply, stored in SQLite and sorted into a priority queue.

Works with any OpenAI-compatible model (Groq, Gemini, OpenRouter, local Ollama) and also runs **fully offline** with a keyword engine, so you can try it without an API key or a credit card.

**Who it's for:** small SaaS teams and agencies that get dozens of form submissions and support emails a day and want the first pass (sorting, contact capture, a draft reply) done before a person opens the inbox.

## See it run

Offline mode on the sample messages, then the HTTP endpoint a web form or n8n would call:

![priority queue](docs/p1-queue.png)

![HTTP endpoint](docs/p1-api.png)

---

## How it works

```mermaid
flowchart LR
    A[Web form / inbox / JSON file] --> B[Triager]
    B -->|API configured| C[LLM<br/>OpenAI-compatible]
    B -->|offline or LLM down| D[Keyword rules]
    C --> E{Valid JSON?}
    E -->|no| C2[Ask model to fix it<br/>1 retry] --> E
    E -->|yes| F[Fill missing fields<br/>with regex extraction]
    D --> G
    F --> G[(SQLite<br/>tickets)]
    G --> H[Priority queue / stats / JSON export]
```

A few things it does that a plain "send it to ChatGPT" script doesn't:

- **Strict output contract.** Model output is parsed and validated against fixed enums. Invalid JSON or an unknown category gets one corrective retry; after that the message falls back to the rules engine instead of crashing the batch.
- **No made-up contacts.** The prompt forbids inventing data, and any field the model leaves empty is backfilled from the text with regex (email, phone, company from the email domain, name from the signature).
- **Graceful degradation.** Rate limits and 5xx errors are retried with backoff. If the provider is down, the pipeline keeps going on the offline engine and records which engine produced each row.
- **Safe replies.** Draft replies never promise refunds, discounts or dates. They're drafts for a human to send, not auto-replies.

## Before / after

| | Manual inbox | With triage |
|---|---|---|
| First look at a new message | whenever someone checks the inbox | seconds after it arrives |
| Routing (sales vs. support vs. complaint) | person reads and forwards | automatic, with a confidence score |
| Contact details into CRM / sheet | copy-paste | structured JSON, one row per message |
| Urgent issues (outages, double charges) | buried in the pile | top of the queue |
| First reply | written from scratch | draft ready to edit |

*The comparison describes the workflow, not measured numbers from a real company.*

## Quick start

```bash
git clone https://github.com/Blackdevil7483/ai-lead-ticket-triage.git
cd ai-lead-ticket-triage
python -m triage run examples/input.json --offline
```

No dependencies beyond Python 3.10+. To use a model, copy the env file and add a free key:

```bash
cp .env.example .env      # set TRIAGE_API_BASE, TRIAGE_API_KEY, TRIAGE_MODEL
python -m triage run examples/input.json -o results.json
```
On Windows Command Prompt (cmd), use copy `.env.example .env` instead of cp.

### Commands

```bash
python -m triage run <file.json> [-o out.json] [--offline]   # triage a batch
python -m triage queue [--category support]                  # most urgent first
python -m triage stats                                       # counts by category/priority
python -m triage serve --port 8000                           # HTTP endpoint
```

### Example run

```
$ python -m triage run examples/input.json --offline -o examples/output.json
INFO    triaging 6 message(s) with rules (offline)
INFO    msg-001  sales       high   Pricing for 60 seats
INFO    msg-002  support     urgent URGENT: dashboard returns 500 for all users
INFO    msg-003  complaint   high   Charged twice this month
INFO    msg-004  partnership low    Integration partnership
INFO    msg-005  support     medium Can't reset my password
INFO    msg-006  other       low    Do you have offices in Europe?

$ python -m triage queue
[urgent] support     ops@brightcart.io      URGENT: dashboard returns 500 for all users
[  high] sales       Laura Becker           Pricing for 60 seats
[  high] complaint   Sam Ortiz              Charged twice this month
[medium] support     Joon Kim               Can't reset my password
[   low] partnership Priya Nair             Integration partnership
[   low] other       unknown                Do you have offices in Europe?
```

One result from [`examples/output.json`](examples/output.json):

```json
{
  "message_id": "msg-001",
  "category": "sales",
  "priority": "high",
  "summary": "Pricing for 60 seats",
  "contact": {
    "name": "Laura Becker",
    "email": "laura.becker@nordwind-logistics.de",
    "company": "Nordwind Logistics",
    "phone": "+49 40 1234 5678"
  },
  "draft_reply": "Hi Laura,\n\nThanks for your interest! ...",
  "confidence": 0.9,
  "engine": "rules"
}
```

## Plugging it into a website or n8n

```bash
python -m triage serve --port 8000

curl -X POST localhost:8000/triage \
  -H "Content-Type: application/json" \
  -d '{"id": "web-42", "sender": "Ana <ana@acme.io>", "subject": "Demo", "body": "Can we book a demo for 30 users?"}'
```

Or in Docker (listens on `0.0.0.0`, so n8n or another container can reach it):

```bash
docker build -t lead-triage . && docker run -p 8000:8000 --env-file .env lead-triage
```

In n8n: *Webhook* (form submission) → *HTTP Request* to `/triage` → *Switch* on `priority` → Slack / email / Google Sheets.

## Project layout

```
triage/
  cli.py        commands and the HTTP server
  pipeline.py   picks LLM or rules, handles fallback
  llm.py        OpenAI-compatible client, validation + retry
  rules.py      offline keyword classifier
  extract.py    regex contact extraction
  replies.py    reply templates for the offline engine
  store.py      SQLite storage and the priority queue
  prompts/system.txt
examples/       sample input and output
tests/          22 tests, the LLM is mocked so CI needs no key
```

## Tests

```bash
pip install pytest
python -m pytest -q
```

## Limitations & next steps

- **Tested on synthetic messages only.** The examples and tests use made-up leads and tickets. Real inboxes have forwarded threads, quoted replies and signatures in other languages, which the regex extraction will sometimes miss.
- **The offline engine is keyword-based.** It's there so the project runs without a key; it's noticeably less accurate than the LLM path on vague or sarcastic messages.
- **English only.** Prompts, rules and reply drafts assume English input.
- **No inbox connection yet.** Input is JSON or an HTTP POST. Reading a real mailbox would mean an IMAP poller (or an n8n Gmail trigger) that feeds `POST /triage`.
- **SQLite is single-node.** Fine for one team; for several workers, swap the store for Postgres.

Next: an IMAP/Gmail input, a small review UI for the priority queue, and a labelled set of real (anonymised) messages to measure accuracy properly.

## About the data

Every message in `examples/` is synthetic: names, companies, emails and phone numbers are made up for testing.

## License

MIT
