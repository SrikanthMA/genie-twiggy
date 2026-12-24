"""Serve a model you trained yourself as an OpenAI-compatible endpoint, so Genie can use it.

A Hugging Face style checkpoint (a folder with config.json and the weights, or a model id):

    pip install torch transformers fastapi uvicorn
    python scripts/serve_local_model.py --model path\\to\\your-model

A model with its own architecture: write a small loader and point at it.

    python scripts/serve_local_model.py --loader my_models.atlas:load --model path\\to\\checkpoint

    # my_models/atlas.py
    def load(model_path):
        model = ...                      # build and load your network
        class Wrapped:
            def generate(self, prompt: str, max_new_tokens: int, temperature: float) -> str:
                return ...               # the text that follows the prompt
        return Wrapped()

Then in .env:

    LLM_BASE_URL=http://localhost:8001/v1
    LLM_MODEL=local
    LLM_TOOL_MODE=prompt                 # unless your model was trained on OpenAI-style tool calls

The server speaks /v1/models and /v1/chat/completions (plain and streamed). It does not do native tool calling, which
is why Genie's prompt mode describes the tools in the system message and reads a JSON answer. If the model does not
follow that format, Genie's built-in engine answers that turn, so nothing unsafe can happen either way.
"""

from __future__ import annotations

import argparse
import asyncio
import importlib
import json
import os
import sys
import threading
import time
import uuid
from collections.abc import Iterator
from typing import Protocol

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

STOP = ("\n### User", "\n### System", "<|endoftext|>")


class Model(Protocol):
    def generate(self, prompt: str, max_new_tokens: int, temperature: float) -> str: ...


def transcript(messages: list[dict]) -> str:
    """A plain chat layout for models without a chat template."""
    parts = []
    for m in messages:
        role = {"system": "System", "assistant": "Assistant"}.get(m.get("role", ""), "User")
        content = m.get("content") or ""
        if isinstance(content, list):  # OpenAI content parts
            content = " ".join(p.get("text", "") for p in content if isinstance(p, dict))
        parts.append(f"### {role}\n{content.strip()}")
    return "\n\n".join(parts) + "\n\n### Assistant\n"


def trim(text: str) -> str:
    cut = min((text.find(s) for s in STOP if s in text), default=-1)
    return (text[:cut] if cut >= 0 else text).strip()


class HuggingFace:
    """Any causal language model that transformers can load."""

    def __init__(self, path: str, device: str | None):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self.torch = torch
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.tok = AutoTokenizer.from_pretrained(path)
        self.net = AutoModelForCausalLM.from_pretrained(path, torch_dtype="auto").to(self.device).eval()

    def prompt(self, messages: list[dict]) -> str:
        if getattr(self.tok, "chat_template", None):
            return self.tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        return transcript(messages)

    def count(self, text: str) -> int:
        return len(self.tok(text)["input_ids"])

    def _inputs(self, prompt: str, max_new_tokens: int, temperature: float) -> dict:
        ids = self.tok(prompt, return_tensors="pt").to(self.device)
        sample = temperature > 0
        return {**ids, "max_new_tokens": max_new_tokens, "do_sample": sample, **({"temperature": temperature} if sample else {}),
                "pad_token_id": self.tok.pad_token_id or self.tok.eos_token_id}

    def generate(self, prompt: str, max_new_tokens: int, temperature: float) -> str:
        inputs = self._inputs(prompt, max_new_tokens, temperature)
        with self.torch.no_grad():
            out = self.net.generate(**inputs)
        return self.tok.decode(out[0][inputs["input_ids"].shape[1]:], skip_special_tokens=True)

    def stream(self, prompt: str, max_new_tokens: int, temperature: float) -> Iterator[str]:
        from transformers import TextIteratorStreamer

        streamer = TextIteratorStreamer(self.tok, skip_prompt=True, skip_special_tokens=True)
        inputs = {**self._inputs(prompt, max_new_tokens, temperature), "streamer": streamer}
        threading.Thread(target=lambda: self.net.generate(**inputs), daemon=True).start()
        yield from streamer


def build_app(model: Model, name: str = "local", max_new_tokens: int = 512) -> FastAPI:
    app = FastAPI(title="Local model for Genie")
    lock = asyncio.Lock()  # one generation at a time: a single model on a single device
    to_prompt = getattr(model, "prompt", transcript)
    count = getattr(model, "count", lambda text: len(text.split()))

    @app.get("/v1/models")
    def models() -> dict:
        return {"object": "list", "data": [{"id": name, "object": "model", "owned_by": "you"}]}

    @app.post("/v1/chat/completions")
    async def chat(request: Request):
        body = await request.json()
        prompt = to_prompt(body.get("messages") or [])
        limit = int(body.get("max_tokens") or body.get("max_completion_tokens") or max_new_tokens)
        temperature = float(body.get("temperature", 0.2))
        rid, created = f"chatcmpl-{uuid.uuid4().hex[:12]}", int(time.time())

        def chunk(delta: dict, finish: str | None = None, usage: dict | None = None) -> str:
            data = {"id": rid, "object": "chat.completion.chunk", "created": created, "model": name,
                    "choices": [] if usage else [{"index": 0, "delta": delta, "finish_reason": finish}]}
            if usage:
                data["usage"] = usage
            return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"

        if not body.get("stream"):
            async with lock:
                text = trim(await asyncio.to_thread(model.generate, prompt, limit, temperature))
            usage = {"prompt_tokens": count(prompt), "completion_tokens": count(text)}
            return JSONResponse({
                "id": rid, "object": "chat.completion", "created": created, "model": name, "usage": usage,
                "choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}],
            })

        async def events():
            async with lock:
                text = ""
                if hasattr(model, "stream"):
                    queue: asyncio.Queue = asyncio.Queue()
                    loop = asyncio.get_running_loop()

                    def pump():
                        for piece in model.stream(prompt, limit, temperature):
                            loop.call_soon_threadsafe(queue.put_nowait, piece)
                        loop.call_soon_threadsafe(queue.put_nowait, None)

                    threading.Thread(target=pump, daemon=True).start()
                    while (piece := await queue.get()) is not None:
                        if any(s in text + piece for s in STOP):
                            text = trim(text + piece)
                            break
                        text += piece
                        yield chunk({"content": piece})
                else:  # no streaming in the model: send the whole answer as one piece
                    text = trim(await asyncio.to_thread(model.generate, prompt, limit, temperature))
                    yield chunk({"role": "assistant", "content": text})
                yield chunk({}, "stop")
                yield chunk({}, usage={"prompt_tokens": count(prompt), "completion_tokens": count(text)})
                yield "data: [DONE]\n\n"

        return StreamingResponse(events(), media_type="text/event-stream")

    return app


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", required=True, help="checkpoint folder or Hugging Face model id")
    ap.add_argument("--loader", help="module:function that loads a model with its own architecture")
    ap.add_argument("--name", default="local", help="the model name Genie sends (LLM_MODEL)")
    ap.add_argument("--device", help="cpu or cuda (default: cuda when available)")
    ap.add_argument("--max-new-tokens", type=int, default=512)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8001)
    args = ap.parse_args()

    if args.loader:
        sys.path.insert(0, os.getcwd())  # a loader module in the folder you run this from
        module, _, func = args.loader.partition(":")
        model = getattr(importlib.import_module(module), func or "load")(args.model)
    else:
        model = HuggingFace(args.model, args.device)
    import uvicorn

    print(f"Serving {args.model} as '{args.name}' on http://{args.host}:{args.port}/v1")
    uvicorn.run(build_app(model, args.name, args.max_new_tokens), host=args.host, port=args.port)


if __name__ == "__main__":
    main()
