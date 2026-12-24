"""Check the LLM settings before running Genie or the evals.

    cd backend
    python -m app.check_llm

Reads LLM_API_KEY, LLM_BASE_URL, LLM_MODEL and LLM_TOOL_MODE from .env, then makes three small calls: a plain reply,
a tool call and a streamed reply. It prints what worked, how long it took, and what to change if something failed.
A model on your own machine (Ollama, LM Studio, scripts/serve_local_model.py) needs no key. The key is never printed.
"""

import json
import sys
import time

import httpx

from .agent.llm import read_action, tool_text
from .config import get_settings

TOOL = {
    "type": "function",
    "function": {
        "name": "search_restaurants",
        "description": "Find restaurants and dishes.",
        "parameters": {
            "type": "object",
            "properties": {"query": {"type": "string"}, "sort_by": {"type": "string", "enum": ["price", "distance", "eta"]}},
        },
    },
}

HINTS = {
    400: "The provider rejected the request. If the message mentions reasoning_effort, remove LLM_REASONING_EFFORT from .env.",
    401: "The key was refused. Check LLM_API_KEY: no quotes, no spaces, and the whole key.",
    403: "The key is not allowed to use this model or API. Check the key's project and that the API is enabled.",
    404: "The model was not found. Check LLM_MODEL against your provider's model list, and LLM_BASE_URL.",
    429: "Rate limit or free quota used up. Wait a minute and try again, or pick a lighter model.",
}


def fail(step: str, why: str) -> None:
    print(f"FAIL  {step}: {why}")
    sys.exit(1)


def call(http: httpx.Client, url: str, body: dict, step: str) -> dict:
    started = time.perf_counter()
    try:
        r = http.post(url, json=body)
    except httpx.HTTPError as e:
        fail(step, f"could not reach {url} ({type(e).__name__}). Check LLM_BASE_URL and your internet connection.")
    if r.status_code != 200:
        fail(step, f"HTTP {r.status_code}: {r.text[:300]}\n      {HINTS.get(r.status_code, '')}")
    print(f"OK    {step} ({time.perf_counter() - started:.1f} s)")
    return r.json()


def main() -> None:
    s = get_settings()
    print(f"Model     {s.llm_model}")
    print(f"Endpoint  {s.llm_base_url}")
    print(f"Thinking  {s.llm_reasoning_effort or 'provider default'}")
    print(f"Tools     {s.llm_tool_mode}")
    if not s.llm_on:
        fail("settings", "LLM_API_KEY is empty. Put it in the .env file in the project folder (next to README.md),"
             " or point LLM_BASE_URL at a model on this machine, such as http://localhost:11434/v1 for Ollama.")
    url = s.llm_base_url.rstrip("/") + "/chat/completions"
    base = {"model": s.llm_model}
    if s.llm_reasoning_effort:
        base["reasoning_effort"] = s.llm_reasoning_effort
    headers = {"Authorization": f"Bearer {s.llm_api_key}"} if s.llm_api_key else {}
    with httpx.Client(timeout=120, headers=headers) as http:
        r = call(http, url, {**base, "messages": [{"role": "user", "content": "Reply with the single word: ready"}]}, "plain reply")
        print(f"      model said: {(r['choices'][0]['message'].get('content') or '').strip()[:60]!r}")

        ask = [
            {"role": "system", "content": "You help people order food. Use the tool to search."},
            {"role": "user", "content": "yo I'm hungry, find me cheap food near me"},
        ]
        if s.llm_tool_mode == "prompt":
            prompted = [{"role": "system", "content": ask[0]["content"] + "\n" + tool_text([TOOL])}, ask[1]]
            r = call(http, url, {**base, "messages": prompted}, "tool use in JSON (prompt mode)")
            said = r["choices"][0]["message"].get("content") or ""
            kind, value = read_action(said)
            if kind != "tool":
                fail("tool use in JSON", f"the model wrote {said[:160]!r} instead of a JSON tool call. Genie will fall back to its"
                     " built-in engine on turns like this. A bigger or instruction-tuned model follows the format more reliably.")
            print(f"      it asked for {value[0]}({json.dumps(value[1], ensure_ascii=False)})")
        else:
            r = call(http, url, {**base, "messages": ask, "tools": [TOOL]}, "tool calling")
            calls = r["choices"][0]["message"].get("tool_calls") or []
            if not calls:
                fail("tool calling", "the model answered in text instead of calling the tool. Use a model with tool calling,"
                     " or set LLM_TOOL_MODE=prompt so Genie describes the tools in the prompt instead.")
            print(f"      it called {calls[0]['function']['name']}({calls[0]['function']['arguments']})")

        started, first = time.perf_counter(), None
        with http.stream("POST", url, json={**base, "messages": ask[1:], "stream": True}) as resp:
            if resp.status_code != 200:
                fail("streaming", f"HTTP {resp.status_code}: {resp.read()[:300]!r}")
            for line in resp.iter_lines():
                if line.startswith("data:") and line[5:].strip() not in ("", "[DONE]"):
                    delta = json.loads(line[5:])["choices"][0:1]
                    if first is None and delta and delta[0].get("delta", {}).get("content"):
                        first = time.perf_counter() - started
        print(f"OK    streaming (first words after {first:.1f} s)" if first else "OK    streaming")
    print("\nAll good. Start Genie and it will use this model; replies will say which engine answered.")


if __name__ == "__main__":
    main()
