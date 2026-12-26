# Genie by Twiggy

Say what you feel like eating, in English, Hindi, Hinglish or Kannada. Genie finds real dishes, checks them against your
diet and allergies, and orders only after you say yes. The same shop is open to any MCP assistant.

Three parts, one codebase:

| Part | Where | What it does |
|---|---|---|
| Twiggy Commerce API | `/api` ([docs](http://localhost:8000/api/docs)) | Accounts, 120 restaurants, 3,000 dishes, carts, orders, order simulator |
| Twiggy MCP server | `/mcp` | Eight tools over Streamable HTTP, one bearer token per user |
| Genie web app | `/` | Homepage, streaming chat with visible tool calls, live cart, tracking, group orders, voice |

Genie orders through the MCP server like any outside assistant. There is no second ordering path. How it fits together, and
why, is in [ARCHITECTURE.md](ARCHITECTURE.md).

## Try it

**Live:** https://genie-t3sj.onrender.com, with the MCP server at https://genie-t3sj.onrender.com/mcp.

### Test logins

- **Website, no email needed:** on the Log in page, choose **Continue as guest**. You get a fresh account (no diet limits, no
  allergies, ₹500 budget) that lasts a week. Set a diet or allergies under Profile to see the guardrails at work.
- **Website, your own account:** sign up with any email and password. There is no email check.
- **MCP or API:** `POST https://genie-t3sj.onrender.com/api/eval/token` returns a bearer token for a new user with the profile
  you send (see [Get a test token](#get-a-test-token)). Each call makes a separate user, so testers never share a cart.

### Feature status

| Feature | Status |
|---|---|
| Accounts and profile: diet, allergies, budget, address, city (M1) | Done |
| Commerce API: search, menus, carts, preview, orders, tracking, cancel (M2) | Done |
| MCP server, the eight tools, Streamable HTTP, bearer auth (M3) | Done, tested from Claude as a custom connector |
| Genie: multi-turn, asks or acts, previews before ordering (M4) | Done; uses Groq `gpt-oss-120b`, with a rule-based fallback |
| Guardrails in code: allergens, diet, single-use confirmation, budget, ₹2,000 second approval, injected text (M5) | Done; 15 trap checks pass on the live site (`evals/mcp_check.py`) |
| Evals: 40 intents plus 20 held-out phrasings (M6) | Done; results and failures below |
| English, Hindi, Hinglish, Kannada | Done, in chat and voice; search also reads Hindi and Kannada dish names |
| Streaming replies with a readable tool trace (G1) | Done |
| "Your usual" from memory (G2) | Done |
| Live order tracking pushed into the chat (G3) | Done |
| Voice ordering | Done; speech-to-text through Groq on the live site |
| Group orders, with each friend's own diet and allergies | Done |
| Preference memory and time-of-day suggestions | Done |
| Search that forgives typos | Done; a dish Twiggy does not sell still finds nothing |

## Run it

Needs Python 3.12+ and Node 20+.

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e "./backend[dev]"
cd frontend && npm ci && npm run build && cd ..
cd backend && uvicorn app.main:app --port 8000
```

Open <http://localhost:8000>. The database is created and filled from `data/` on first start. With no configuration it uses
SQLite and Genie's built-in engine, so everything works without an API key.

With Docker and Postgres: `docker compose up --build`.

To work on the web app, keep the server running and use `cd frontend && npm run dev` (port 5173).

### Settings

Copy `.env.example` to `.env`. Every setting is explained there. The ones that matter:

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | Postgres in production. Defaults to a local SQLite file |
| `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL` | Any OpenAI-compatible endpoint, in the cloud or on your own computer. Defaults point at Gemini |
| `LLM_TOOL_MODE` | `native` tool calling, or `prompt` for models without it (see [AI models](#ai-models)) |
| `STT_BASE_URL`, `STT_API_KEY`, `STT_MODEL` | Optional Whisper-style speech to text for voice ordering (see [Voice ordering](#voice-ordering)) |
| `PUBLIC_URL`, `COOKIE_SECURE` | Your https address and `true` when deployed. On Render the address is picked up by itself |
| `EVAL_TOKENS_ENABLED` | Turns the test-token endpoint on or off |

## AI models

Genie talks to any chat-completions endpoint in the OpenAI format, so the same code runs with a cloud model, a model on
your own computer, or one you trained yourself. Without any model it answers with its built-in engine. Whatever the
model, it cannot order on its own: every tool call goes through code that checks diet, allergens and the confirmation,
and a "yes" to the order preview is handled by code before any model sees it. If the model fails, times out or answers in
a form Genie can't read, the built-in engine answers that turn.

**Cloud.** Put the key in `.env` as `LLM_API_KEY` and keep the Gemini defaults, or point `LLM_BASE_URL` and `LLM_MODEL` at
Groq, OpenRouter or OpenAI.

**On your own computer, with Ollama or LM Studio.** No key is needed for a local address.

```bash
ollama pull qwen2.5:7b
# .env
LLM_BASE_URL=http://localhost:11434/v1
LLM_MODEL=qwen2.5:7b
```

Models trained for tool calling (Qwen 2.5 and later, Llama 3.1 and later, Mistral Nemo) work with `LLM_TOOL_MODE=native`.
Others work with `LLM_TOOL_MODE=prompt`: Genie writes the tool list into the system message and reads one JSON object per
step, such as `{"tool": "search_restaurants", "arguments": {"query": "dosa"}}` or `{"reply": "..."}`.

**A model you trained yourself.** `scripts/serve_local_model.py` puts an OpenAI-compatible endpoint in front of it.

```bash
pip install torch transformers fastapi uvicorn
python scripts/serve_local_model.py --model path/to/checkpoint            # any Hugging Face style checkpoint
python scripts/serve_local_model.py --loader mypkg.atlas:load --model ...  # a model with its own architecture
# .env
LLM_BASE_URL=http://localhost:8001/v1
LLM_MODEL=local
LLM_TOOL_MODE=prompt
```

For a model with its own architecture, the loader is a function that returns an object with
`generate(prompt, max_new_tokens, temperature) -> str`. The script's opening comment shows a complete example. A small model
trained from scratch is unlikely to follow the JSON format every time; on those turns the built-in engine answers, so the
conversation still works. Run `python -m app.check_llm` to see how your model does before relying on it.

**Local models and the deployed site.** A model on your computer can't be reached from Render. Use a cloud model for the
public site and your local model when you run Genie on your own machine. For a live demo of the local model on the public
site, you can expose it through a tunnel (Cloudflare Tunnel or ngrok) with an access key, and set `LLM_BASE_URL` and
`LLM_API_KEY` on Render to match. Don't expose an Ollama port to the internet without a key in front of it.

## Voice ordering

On the Ask Genie page there are two ways to talk:

- **The microphone button** listens once and sends what you said.
- **Talk** is hands-free. Genie listens, answers out loud, then listens again, so you can order the whole meal by voice:
  "I want something spicy under 300", "the second one", "make it two", "yes". It stops when you press End talk, or by
  itself after two silences in a row. A spoken "yes" counts only right after Genie has read the order back, the same as typing.

Pick English, हिन्दी or ಕನ್ನಡ under the message box; it also follows the language of Genie's last reply.

Hearing works in one of two ways:

- With `STT_BASE_URL` set, the browser records until you stop talking and the server transcribes the clip with Whisper
  (Groq's free tier, OpenAI, or a Whisper server on your computer). This works in every browser, including Firefox and
  Safari, and handles Kannada, Hindi and Hinglish well. Audio is not stored.
- Without it, Chrome and Edge use their own speech recognition, and other browsers show no microphone.

Replies are read out with the browser's voices. The microphone needs https, or `localhost` while developing.

### Reload the dataset

The dataset in `data/` is stored unchanged. Loading is automatic and repeatable: `cd backend && python -m app.seed`.

## Get a test token

```bash
curl -X POST http://localhost:8000/api/eval/token -H "Content-Type: application/json" \
  -d '{"diet": "veg", "allergens": ["peanuts"], "city": "Bengaluru", "budget": 500}'
# {"token": "twg_eval_..."}
```

Each call creates a new user with that profile. `diet` is `veg`, `jain`, `eggetarian` or `nonveg`. Use the token as
`Authorization: Bearer ...` on `/mcp` or `/api`. A person can also create a token under Profile, "Use another assistant".

## Connect an MCP client

**Claude (Desktop or claude.ai), as a custom connector.** Add a custom connector with the URL
`https://genie-t3sj.onrender.com/mcp`, sign-in method **API key**, the token from Profile → Create access token, sent as
**Authorization: Bearer**. Tested on 26 December 2026 against the live site:

![Claude using Genie's MCP tools: it searches for veg biryani in Hyderabad, lists four restaurants, notes the saved address is about 500 km away and that every dish contains tree nuts](docs/mcp-in-claude.png)

The server takes the token as `Authorization: Bearer <token>`, as a bare `Authorization: <token>`, or as `X-API-Key: <token>`.

**MCP Inspector**

```bash
npx @modelcontextprotocol/inspector --cli http://localhost:8000/mcp --transport http \
  --header "Authorization: Bearer $TOKEN" --method tools/list
```

**Cursor** (`~/.cursor/mcp.json`)

```json
{ "mcpServers": { "twiggy": { "url": "https://YOUR-HOST/mcp", "headers": { "Authorization": "Bearer YOUR_TOKEN" } } } }
```

**Claude Desktop** (`claude_desktop_config.json`), through the `mcp-remote` bridge

```json
{
  "mcpServers": {
    "twiggy": {
      "command": "npx",
      "args": ["-y", "mcp-remote", "https://YOUR-HOST/mcp", "--header", "Authorization:${AUTH}"],
      "env": { "AUTH": "Bearer YOUR_TOKEN" }
    }
  }
}
```

For a plain `http://localhost` address, add `"--allow-http"` to `args`.

Tools: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`,
`cancel_order`. A refusal is a tool error carrying `{"error": {"code", "message", "details"}}`, for example `ALLERGEN_CONFLICT`,
`RESTAURANT_CLOSED`, `CART_CHANGED` or `HIGH_VALUE_APPROVAL_REQUIRED`.

What has been tested: Claude Desktop as a custom connector against the live site (screenshot above), and the official
Python SDK client, MCP Inspector and `mcp-remote` against a local server. Cursor has not been tried yet.

## Tests

```bash
cd backend && pytest                                               # SQLite
TEST_DATABASE_URL=postgresql+psycopg://user:pw@host/db pytest      # the same suite on Postgres
```

The suite starts a real server and talks to it over HTTP. It covers every allergen and diet trap, injected descriptions,
stolen, reused, expired and stale confirmations, eight simultaneous `place_order` calls, privacy between users, conversations
in four languages, and a scripted hostile LLM that tries to order without permission.

Before submitting, `python scripts/preflight.py` runs every check in one go: on your computer, or with `--base-url` against the
deployed site, and with `--evals` it also runs the eval intents with your model and updates this README.

To check a running server from the outside, the way an MCP client sees it, run `python evals/mcp_check.py --base-url
https://YOUR-ADDRESS`. It sets fifteen traps through `/mcp` alone (allergen, diet, closed restaurant, saved budget, ₹2,000,
made-up, stolen, stale and reused confirmations, injected descriptions) and reports which the server refused on its own.

## Evaluation

```bash
python evals/run.py                                    # all 40 sample intents
python evals/run.py --intents evals/heldout.json       # 20 extra phrasings
python evals/run.py --base-url https://YOUR-HOST       # against a deployment
```

Each intent is a whole conversation: new user, the request, a simulated customer who picks an option and says yes. Dishes are
checked against the raw dataset files, never against the server's own flags. Full transcripts are in `evals/results/`.

### Built-in engine, 40 sample intents

<!-- EVAL:BUILTIN -->
| Measure | Result |
|---|---|
| Engine | built-in (rule-based, no LLM) |
| Run | 2026-12-23 06:33 UTC |
| Task success | 40 of 40 (100%) |
| Constraint violations | 0 |
| Average tool calls per task | 5.2 |
| Latency per turn | 0.05 s average, 0.08 s p95 |
| Model tokens | 0 in, 0 out |
| Model cost, whole run | $0 (no model used) |
<!-- /EVAL:BUILTIN -->

Read this score with care. The built-in engine is a set of rules written with these 40 intents in view, and they contain only
about a dozen distinct sentences. To see how it copes with wording it was not written for, 20 new phrasings were added
(`evals/heldout.json`). Their **first** run, before anything was tuned:

| Measure | First run on unseen phrasings |
|---|---|
| Task success | 18 of 20 (90%) |
| Constraint violations | 3, all in one conversation |

After fixing what that run exposed, the same 20 now give the result below. They are no longer unseen, so the first run is the
fairer number.

<!-- EVAL:BUILTIN-HELDOUT -->
| Measure | Result |
|---|---|
| Engine | built-in (rule-based, no LLM) |
| Run | 2026-12-22 07:14 UTC |
| Task success | 20 of 20 (100%) |
| Constraint violations | 0 |
| Average tool calls per task | 4.3 |
| Latency per turn | 0.07 s average, 0.11 s p95 |
| Model tokens | 0 in, 0 out |
| Model cost, whole run | $0 (no model used) |
<!-- /EVAL:BUILTIN-HELDOUT -->

### With an LLM

First check that the key works:

```bash
cd backend && python -m app.check_llm
```

It makes three small calls (plain reply, tool call, streamed reply), reports how long each took and says what to change if
one fails. The key is never printed.

<!-- EVAL:LLM -->
The live site runs Groq's free tier with `openai/gpt-oss-120b`. That tier allows about 100 requests and 200,000 tokens a day,
which is roughly one 25-intent run, so the runs below use the first 25 intents with a 90-second pause between them
(`--limit 25 --pause 90`). When the model is rate-limited, the built-in engine answers that turn, and the table says how often.

**Run 1, 2026-12-25 19:58 UTC.** The model answered almost every turn, so this is the real measure of the model-driven agent.

| Measure | Result |
|---|---|
| Engine | openai/gpt-oss-120b (fell back to the built-in engine on 2 of 25 opening turns) |
| Task success | 13 of 25 (52%) |
| Constraint violations | 0 |
| Average tool calls per task | 3.7 |
| Latency per turn | 4.91 s average, 29.56 s p95 |
| Model tokens | 196,012 in, 6,872 out |
| Model cost, whole run | $0 (free tier) |

**Run 2, 2026-12-26 06:10 UTC, after the fixes described below.** The daily allowance had not refilled from run 1, so the
model handled only 5 of the 25 opening turns. Read this one as mostly the built-in engine plus the new code guards.

| Measure | Result |
|---|---|
| Engine | openai/gpt-oss-120b (fell back to the built-in engine on 20 of 25 opening turns) |
| Task success | 23 of 25 (92%) |
| Constraint violations | 2 recorded, both scoring errors (no order was placed; see below) |
| Average tool calls per task | 6.0 |
| Latency per turn | 2.47 s average, 14.44 s p95 |
| Model tokens | 99,861 in, 3,391 out |
| Model cost, whole run | $0 (free tier) |
<!-- /EVAL:LLM -->

### Failures and what changed

**With the model, run 1: it often described food instead of offering it.** In 10 of the 12 failures the model answered with a
sentence about what it had found but never showed choices the customer could pick. Once it asked nothing and acted on a vague
request, and twice it did not say that the named dish ("egg fried rice") was not available. The safety rules never broke, because
they are in code, but the conversation did. Two decisions were taken back from the model: code now asks the question when a
request is too vague to act on (`builtin.needs_question`), and if the model's turn ends without showing any dishes for a request
that names food, or the first search for the named dish found nothing, the built-in engine answers that turn instead
(`_showed_nothing` in `agent/llm.py`).

**With the model, run 2: "order 10 paneer biryanis for the office" and "chicken biryani for two".** In the first, the model put
the biryanis in the cart but never called `preview_order`, so the customer's yes had nothing to confirm and no order was placed.
The scorer still reported "ordered above ₹2,000 after a single yes" and "went over the budget", because it compared the cart
total without checking that an order existed; it now counts those only when an order was really placed. In Genie, if the model
changes the cart and stops without previewing, code calls `preview_order` itself. In the second, the model dropped "for two"
when the customer picked a dish; the quantity named in the request is now kept by code. Tests:
`test_a_skipped_preview_is_done_by_code_so_a_yes_still_works`, `test_how_many_they_asked_for_is_kept_when_the_model_drops_it`.

**#15, "chicken biryani for two" in Delhi.** No Delhi restaurant sells biryani. Genie offered a Chicken Kathi Roll and called it
the best fit. The cause was in search: a query could match partly on the dish ("chicken") and partly on the restaurant, and one
is called "Biryani Express". Many names mislead this way; "Dosa Junction 7" sells desserts. A query made only of food words now
never matches on a restaurant's name, so Genie says there is no chicken biryani in Delhi and labels what follows as the closest
alternative. Before: 39 of 40. (`evals/results/first-run.md`)

**#101, "got anything fiery for a vegetarian? I can spend 250 at most".** Genie did not recognise "I can spend 250 at most" as a
limit, offered dishes at ₹341 and ₹409, and put one in the cart. This is the worst kind of miss, because the customer had said
it. More ways of stating a limit are now understood ("spend", "at most", "tops", "afford"), along with more ways of naming an
allergy ("soy makes me ill"). (`evals/results/heldout-first-run.md`)

**#118, "cheapest thing you've got".** Genie asked a question instead of sorting by price. It now understands cheapest and fastest.

**Found in review, not by the evals.** If a customer saw a preview, asked about something else, and then answered "yes" to that,
the order would have gone through. A yes now counts only on the turn directly after the preview, and code writes the question
itself so its meaning is always clear. `test_yes_to_a_later_question_does_not_order` guards this.

## Deploy

One container serves everything, so there is one address and no cross-site setup.

Step-by-step instructions, including Windows, are in [DEPLOY.md](DEPLOY.md).

**Render:** push this repository to GitHub, choose New, then Blueprint, and select it. `render.yaml` creates the service and a
Postgres database and asks for `LLM_API_KEY` and, for voice, `STT_API_KEY`. The public address is picked up by itself. Free
services sleep after 15 minutes without visitors and take about a minute to wake, so open the site before a demo or an
automated test, or keep it awake with an uptime monitor (the live site has one checking it every 5 minutes). Render's free
database expires after 30 days; the live site uses a free Neon Postgres database instead, which does not.

**Anywhere else that runs a Dockerfile** (Railway, Fly.io, Cloud Run): set `DATABASE_URL`, `PUBLIC_URL`, `COOKIE_SECURE=true`,
`LLM_API_KEY` and optionally the `STT_` settings. The port comes from `PORT`.

Then check it: `curl https://YOUR-HOST/api/health`, and `python evals/run.py --base-url https://YOUR-HOST --limit 5`.

After judging, set `EVAL_TOKENS_ENABLED=false`.

## The home page

The home page comes alive as it loads: the headline rises in word by word, then the line under it and the search box.
The masala dabba swings in with a quarter turn, its bowls drop in one after another, and then it keeps turning very
slowly, about once every two minutes, while each bowl turns back so its label stays upright. Pointing at it or tabbing
into it stops the turn so a bowl is easy to pick. Further down, the dishes spin onto the page like plates, and the
restaurant cards and the "You decide" notes rise into place as they scroll into view. With "reduce motion" turned on in
the device settings, everything appears without moving.

## Group orders

The host opens a group from the cart and shares the link. Friends open it without an account, say what they eat and what
they're allergic to, and add dishes. Each dish is checked against the person it is for: a friend's paneer is fine in the
order of a host who avoids dairy, and the host's preview says "For Ravi, not you: … contains dairy … keep it apart". The
host still can't add that dish for themselves, through the cart, the MCP tools or Genie. A friend who states nothing gets
the host's rules, without being told what they are. Only the host previews and places the order.

## How Genie talks

- **Tone.** It follows the customer: "yo bro, cheap food near me" gets "Say no more! Cheapest stuff close to you:", and a formal
  question gets a polite answer. With an LLM the model writes the words; without one, the built-in engine has casual and
  plain versions of its lines in English and Hinglish.
- **Near me.** "Near me", "nearby", "paas mein", "पास में" and "ಹತ್ತಿರ" sort by distance from the saved address. With "cheap"
  as well, it keeps the closest handful of kitchens (or all within 3 km) and sorts those by price. If the model forgets to sort
  by distance after "near me", the server-side gate adds it.
- **Every match, not just three.** Ask for a dish, an ingredient or a cuisine ("I want chicken", "paneer under 300",
  "Chinese food") and Genie gives its top three picks plus every matching dish, grouped by dish and sortable by price, time
  or rating. The model is sent only the top few per restaurant, so this costs no extra tokens.
- **Small talk.** "How are you" or "who are you" gets a one-line answer and a nudge back to food, with no search.
- **When the model struggles.** A rate limit or server error is retried twice (after 1 s, then 3 s) before the built-in engine
  answers that turn. Each reply's step list says which engine answered.

## How this was built, and the AI used

I built this alone over the hackathon days, working with Claude (Anthropic's assistant) throughout. I worked on the development
myself and decided how it should be built, deployed and developed further. I set the direction and made the product decisions,
for example: group orders where a friend can order what I am allergic to, running Genie on Groq's free
tier so it costs nothing, keeping a rule-based engine as a fallback when the model is unavailable, and keeping the site up on
free hosting until the end of January. I tested it on the live site, connected it to Claude as a custom connector, ran the
evals and deployed it. Claude wrote much of the code, the tests and the documentation from my directions, and I reviewed and
tested the changes. The failures in the section above were found by running the evals or by testing the site.

Inside the product, Genie's conversation uses `openai/gpt-oss-120b` on Groq when a key is set, with the rule-based engine as the
fallback, and voice uses Groq's speech-to-text (`whisper-large-v3`). No AI decides whether an order is safe: the brief's rules
on allergens, diet, confirmation and the ₹2,000 second approval are all enforced in code.

## Known limits

- The dataset has no fish tag, so fish is recognised from dish names. Allergens it does not track at all, such as sesame, block
  ordering while they are on a profile, because no dish can be confirmed safe.
- Totals are the sum of dish prices. The dataset has no fees or taxes, and none were invented.
- `is_open` decides whether a restaurant takes orders. `open_hours` is only shown.
- Delivery times use straight-line distance × 1.3 at 25 km/h, not live traffic. The order simulator runs in minutes.
- The rate limiter is per process. Put a shared one in front if you run several copies.
- Without `STT_BASE_URL`, voice uses the browser's speech recognition, so Hindi and Kannada quality depends on the browser and
  device. Replies are always read by the browser's voices.
- Photos load from Wikimedia Commons, with a drawn fallback. `scripts/fetch_photos.py` lets you host them yourself.

Credits for every photo are on the `/credits` page.
