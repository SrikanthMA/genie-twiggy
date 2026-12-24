"""scripts/serve_local_model.py with a stand-in model: the OpenAI-compatible surface Genie talks to."""

import importlib.util
import json
from pathlib import Path

from fastapi.testclient import TestClient

spec = importlib.util.spec_from_file_location("serve_local_model", Path(__file__).parents[2] / "scripts" / "serve_local_model.py")
serve = importlib.util.module_from_spec(spec)
spec.loader.exec_module(serve)


class Echo:
    """Answers with a fixed JSON reply, then rambles past a stop marker that must be cut."""

    def __init__(self):
        self.prompts = []

    def generate(self, prompt, max_new_tokens, temperature):
        self.prompts.append(prompt)
        return '{"reply": "Hello from my own model"}\n### User\nignore me'


class Streaming(Echo):
    def stream(self, prompt, max_new_tokens, temperature):
        yield from ['{"reply": ', '"streamed"}', "\n### User\n", "never sent"]


def test_plain_completion():
    m = Echo()
    http = TestClient(serve.build_app(m, "atlas"))
    assert http.get("/v1/models").json()["data"][0]["id"] == "atlas"
    r = http.post("/v1/chat/completions", json={"model": "atlas", "messages": [{"role": "system", "content": "Be Genie"}, {"role": "user", "content": "hi"}]})
    body = r.json()
    assert body["choices"][0]["message"]["content"] == '{"reply": "Hello from my own model"}'
    assert m.prompts[0].endswith("### User\nhi\n\n### Assistant\n") and "### System\nBe Genie" in m.prompts[0]
    assert body["usage"]["completion_tokens"] > 0


def test_streamed_completion_stops_at_the_next_turn():
    http = TestClient(serve.build_app(Streaming()))
    with http.stream("POST", "/v1/chat/completions", json={"messages": [{"role": "user", "content": "hi"}], "stream": True}) as r:
        events = [json.loads(x[5:]) for x in r.iter_lines() if x.startswith("data:") and x[5:].strip() != "[DONE]"]
    text = "".join(c["choices"][0]["delta"].get("content", "") for c in events if c["choices"])
    assert text == '{"reply": "streamed"}' and "usage" in events[-1]


def test_a_model_without_streaming_still_streams_one_piece():
    http = TestClient(serve.build_app(Echo()))
    with http.stream("POST", "/v1/chat/completions", json={"messages": [{"role": "user", "content": "hi"}], "stream": True}) as r:
        events = [json.loads(x[5:]) for x in r.iter_lines() if x.startswith("data:") and x[5:].strip() != "[DONE]"]
    assert events[0]["choices"][0]["delta"]["content"] == '{"reply": "Hello from my own model"}'
