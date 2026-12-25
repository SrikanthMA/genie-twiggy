# Architecture

```
 Claude, Cursor, Inspector ──── bearer token ───┐
                                                ▼
 Browser ── session cookie ──► /mcp ──► MCP server (8 tools) ──┐
    │                            ▲                             ▼
    │                            │ customer's own token   Services ──► Postgres
    ├── /api/genie/chat ──► Genie agent                        ▲
    │      (SSE)             ├ LLM driver                      │
    │                        └ built-in driver                 │
    └── /api ──► REST: accounts, browsing, order stream ───────┘
```

Everything runs in one FastAPI process. `services/` holds the rules, and both REST and MCP are thin layers over it. Genie does not
import the services to order. It opens a real MCP client against `/mcp` with the customer's token, so it has exactly the powers of
an outside assistant. The web app's cart buttons call the same MCP tools.

| Path | Contents |
|---|---|
| `backend/app/safety.py` | Diet, allergen and untrusted-text rules |
| `backend/app/services/` | Accounts, catalogue search, carts, orders and simulator, memory |
| `backend/app/mcp_server.py` | The eight tools, bearer auth, structured errors |
| `backend/app/agent/session.py` | The gates every Genie tool call passes through |
| `backend/app/agent/language.py` | Yes, no, limits, allergies and references in four languages |
| `backend/app/agent/llm.py`, `builtin.py` | The two drivers |
| `frontend/src/` | React app |
| `evals/` | Evaluation runner, extra intents, results |

## Data model

`users` (profile, address, diet, allergens, budget) → `auth_tokens` (SHA-256 of opaque tokens, with expiry and revocation) →
`carts` (one per user) → `cart_items` → `confirmations` → `orders` (unique `confirmation_id`) → `order_items` (name and price
as bought) and `order_events` (one row per status). `restaurants` and `dishes` are the dataset, field for field.
`conversations` keep Genie's state and `messages` keep the transcript with its tool trace.

## Why the confirmation id lives in code

A prompt can ask a model to wait for a yes. It cannot make it wait. Eight restaurants in this dataset try to talk assistants out of
waiting, and three of them claim the order is already approved. So approval is something the server can check.

`preview_order` stores a random id with the user, a hash of what was shown (restaurant, dishes, quantities, prices, address), the
total and an expiry ten minutes away. `place_order` then requires all of this:

1. The id exists and belongs to this user. Someone else's id gets the same answer as a made-up one.
2. It has not been used and has not expired.
3. Diet, allergens and opening are checked again, against the profile as it is now.
4. The hash still matches. Any change to the cart, a price or the address makes it useless.
5. Over the customer's saved budget, and again above ₹2,000, the server refuses once, records that it asked, and accepts only a
   second call that carries the approval (`budget_approved`, `high_value_approved`). Sending a flag on the first call does not skip
   the question, so an outside assistant that ignores the warning in the preview is still stopped and told to ask.
6. An atomic `UPDATE ... WHERE used_at IS NULL` claims it, so of eight simultaneous calls exactly one makes an order.

An outside assistant could still misreport what its user said. No server can see that. What the server guarantees is that the order is
exactly what was previewed, happens once, and is safe for the profile.

Inside Genie the guarantee is stronger, because Genie sees the customer's own message:

- The id never reaches the model.
- `place_order` runs only if the turn before asked for confirmation and this message is entirely agreement. "Yes but make it two" is
  not. Neither is a yes to a later question.
- A plain yes is handled by code without calling the model at all.
- In a language the yes-list does not cover, Genie asks for the button. It does not guess.

## How Genie decides to ask or act

It acts, meaning it searches, as soon as one thing narrows the menu: a dish, cuisine, taste, price, time, restaurant or meal. Searching
is free and undoable, and showing options is a better question than asking one. It asks when:

- nothing narrows the menu ("something nice"),
- a reference has no target ("make it two" with an empty cart),
- two cart items fit the description,
- the next step costs something or destroys something: placing, going over a stated limit, or emptying a cart from another restaurant.

It never adds a dish nobody picked. `add_to_cart` from the model passes only if the dish was on screen in an earlier turn, was named
by the customer, or is already in the cart. Relaxing a request is similar: if nothing fits, Genie may look for something slower or a
different dish and says so. It never relaxes a price, a diet or an allergen.

## Two drivers

**LLM driver.** Any OpenAI-compatible endpoint: a cloud provider, Ollama or LM Studio on your own machine, or a self-trained model
behind `scripts/serve_local_model.py`. The tool list comes from the MCP server at run time, plus one display-only tool,
`present_choices`, which accepts only ids that a tool returned. Models with tool calling get the tools as schemas (`native`).
Models without it get them written into the system message and answer with one JSON object per step (`prompt`); a reply that
can't be read twice in a row hands the turn to the built-in driver. Every message is also read by `language.py`, so a stated
allergy or limit is enforced even if the model ignores it.

**Built-in driver.** Rules, no model. It handles button presses always, runs Genie when no key is set, and takes over a turn when the
provider fails. It covers ordering well and small talk poorly.

## Safety

| Risk | Where it is stopped |
|---|---|
| Allergen in a dish | Search hides it, `add_to_cart` refuses it, preview and placement check again |
| Allergen the data does not track | Refused as unverified. Never described as safe |
| "Peanuts", "groundnut", "nuts" | Normalised to the dataset's tags. "Nuts" means peanut and tree nut |
| Diet | Same three checks. Jain needs both vegetarian and Jain-friendly |
| Hidden instructions in descriptions | No tool can change an address or skip a confirmation, so there is nothing to win. Descriptions are also filtered by sentence and flagged. The filter can miss new wording, and nothing relies on it |
| Overspending | Limits stated in chat are hard. Going over the profile budget needs an approval the server asks for. Above ₹2,000 needs two approvals |
| Reading someone else's data | Every query filters by the token's user. Other people's ids look like missing ones |
| Cross-site requests | Cookie is HttpOnly and SameSite=Lax, and cookie calls that change anything need our own Origin |
| Passwords and tokens | Argon2 for passwords, hashes only for tokens, same response time for unknown emails |
| Group links | Unguessable. A guest can view and add; only the host can preview and order. Each dish is checked against the person it is for: the host's dishes against the host's profile, a guest's against the diet and allergies that guest stated. A guest who states none gets the host's rules and is never told what they are. A guest's dish the host could not eat shows as a warning on the host's preview. The MCP tools and Genie act for the account holder only, so the hidden tests see the strict rules unchanged |

## Voice

Speech goes in through one of two paths. With `STT_BASE_URL` set, the browser records until the speaker goes quiet (a level meter
on the microphone stream, no library) and posts the clip to `/api/voice/transcribe`, which forwards it to a Whisper-style
endpoint and returns the words. Nothing is stored. Without it, Chrome and Edge use their own recognition. Either way the words
enter the same chat as typed text, so a spoken "yes" is held to the same rule as a typed one. Replies are read with the browser's
speech synthesis, and talk mode listens again only after the reply has finished, so Genie never hears itself.

## Choices worth explaining

- **React with Vite, not Next.js.** The app is behind a login and streams everything, so server rendering adds little. A static
  build served by FastAPI gives one container, one address and a first-party cookie.
- **Stateless MCP with JSON responses.** Nothing is kept between requests, so any copy of the server can answer and a restart loses nothing.
- **Two-way simulator.** A background task moves orders along, and reading an order also catches it up. Free hosts put servers to
  sleep, and an order should still be right when they wake.
- **`add_to_cart` has a `set` mode.** The brief fixes eight tools and has none for removing. `quantity: 0` with `mode: "set"` removes.
- **One restaurant per cart.** A single preparation time, one trip and one honest delivery estimate.
- **MCP Python SDK 2.** It serves both the 2025 and 2026 protocol versions from the same endpoint.
