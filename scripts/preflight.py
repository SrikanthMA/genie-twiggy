"""Everything to check before you submit, in one command.

    python scripts/preflight.py                         on your computer, before you push
    python scripts/preflight.py --base-url https://...  the deployed site, after Render says Live
    python scripts/preflight.py --evals                 also run the 40 eval intents with your AI model and update the README

On your computer it checks the AI model settings, starts a temporary Genie, and runs every check against it. With --base-url it
runs the same checks against the live site. It ends with a list of what passed, what failed and what to do about each.
Nothing here prints your keys.
"""

import argparse
import subprocess
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "evals"), str(ROOT / "backend")]

import mcp_check  # noqa: E402
import run as evals  # noqa: E402

BRIEF_PROFILE = {"diet": "veg", "allergens": ["peanuts"], "city": "Bengaluru", "budget": 500}
results: list[tuple[bool, str, str]] = []  # passed, what, what to do if it failed


def check(ok: bool, what: str, fix: str = "") -> bool:
    results.append((ok, what, fix))
    print(f"{'PASS' if ok else 'FAIL'}  {what}")
    return ok


def model_settings() -> bool:
    from app.config import get_settings

    s = get_settings()
    print(f"AI model   {s.llm_model if s.llm_on else 'none, the built-in engine answers'} ({s.llm_tool_mode} tools)")
    print(f"Voice      {'Whisper at ' + s.stt_base_url if s.stt_on else 'browser speech recognition only'}\n")
    if not s.llm_on:
        return check(False, "An AI model is set up", "Put LLM_API_KEY in the .env file next to README.md (see DEPLOY.md step 1)")
    done = subprocess.run([sys.executable, "-m", "app.check_llm"], cwd=ROOT / "backend", capture_output=True, text=True)  # noqa: S603
    last = (done.stdout.strip().splitlines() or [""])[-1]
    return check(done.returncode == 0, f"The AI model answers, calls tools and streams ({last})",
                 "Run  cd backend  then  python -m app.check_llm  to see which step failed and why")  # fmt: skip


def live_checks(base: str, local: bool) -> None:
    try:
        for attempt in range(8):  # a sleeping free Render service needs about a minute
            try:
                health = httpx.get(f"{base}/api/health", timeout=20).json()
                break
            except httpx.HTTPError:
                if attempt == 7:
                    raise
                print("      waiting for the server to wake up…")
                time.sleep(10)
    except httpx.HTTPError as e:
        check(False, f"{base} answers", f"Could not reach it ({type(e).__name__}). Check the address and that Render shows Live")
        return
    check(health.get("ok") is True, f"{base} answers")
    if not local:
        check(base.startswith("https://"), "The site is served over https", "Cookies and the microphone need https")
        check(bool(health.get("llm")), f"The live site uses an AI model ({health.get('model')})",
              "Add LLM_API_KEY in Render, Environment, then save; the service restarts by itself")  # fmt: skip
        if not health.get("voice_transcription"):
            print("note  Voice uses the browser's recognition only. Add STT_API_KEY in Render for Whisper in every browser.")

    r = httpx.post(f"{base}/api/eval/token", json=BRIEF_PROFILE, timeout=60)
    token = r.json().get("token") if r.status_code == 200 else None
    if not check(bool(token), "POST /api/eval/token returns a token for the brief's example profile",
                 "Set EVAL_TOKENS_ENABLED=true (it is on in render.yaml); turn it off only after judging"):  # fmt: skip
        return
    c = mcp_check.Customer.__new__(mcp_check.Customer)
    c.base, c.headers = base, {"Authorization": f"Bearer {token}"}
    names = mcp_tools(c)
    want = {"search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order", "place_order", "track_order", "cancel_order"}
    check(want <= names, "The MCP server lists all eight tools to an outside client", f"Missing: {', '.join(sorted(want - names))}")

    failed = [label for label, ok in mcp_check.checks(base) if not ok]
    check(not failed, "Every guardrail trap is refused by the server itself (15 checks)", "Failed: " + "; ".join(failed))

    turn = evals.Customer(base, BRIEF_PROFILE).say("I'm vegetarian, no peanuts. Something spicy under ₹300 in 30 minutes?")
    engine = turn["engine"]
    check(bool(turn["options"]), f"Genie offers dishes for the brief's example request ({len(turn['options'])} shown)",
          "Look at the conversation on the site to see what it said instead")  # fmt: skip
    check(local or engine != "built-in", f"Genie answers a real request (answered by {engine})",
          "The model call failed on the live site. Open Logs in Render and look for 'LLM unavailable'")  # fmt: skip


def mcp_tools(c) -> set[str]:
    import asyncio

    import httpx2
    from mcp import Client
    from mcp.client.streamable_http import streamable_http_client

    async def go():
        http = httpx2.AsyncClient(headers=c.headers, timeout=60)
        async with http, Client(streamable_http_client(f"{c.base}/mcp", http_client=http)) as client:
            return {t.name for t in (await client.list_tools()).tools}

    return asyncio.run(go())


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base-url", help="the deployed site, such as https://genie-xxxx.onrender.com")
    ap.add_argument("--evals", action="store_true", help="run the 40 eval intents and write the results into the README")
    a = ap.parse_args()

    if a.base_url:
        print(f"Checking the live site {a.base_url}\n")
        live_checks(a.base_url.rstrip("/"), local=False)
    else:
        print("Checking this computer\n")
        model_settings()
        proc, base = evals.start_server()
        try:
            live_checks(base, local=True)
        finally:
            proc.terminate()
    if a.evals:
        cmd = [sys.executable, str(ROOT / "evals" / "run.py"), "--write-readme"] + (["--base-url", a.base_url] if a.base_url else [])
        print("\nRunning the evals; this takes a few minutes with a model…\n")
        check(subprocess.run(cmd).returncode == 0, "Evals ran and the README has the new numbers")  # noqa: S603

    bad = [r for r in results if not r[0]]
    print("\n" + ("Everything passed. Ready to submit." if not bad else f"{len(bad)} to fix:"))
    for _, what, fix in bad:
        print(f"  - {what}: {fix}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
