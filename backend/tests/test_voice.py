"""Speech to text on the server, through a stand-in Whisper endpoint."""

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest


@pytest.fixture
def whisper(settings):
    seen: list[bytes] = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            seen.append(self.rfile.read(int(self.headers["Content-Length"])))
            body = b'{"text": " masala dosa, two please "}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    settings(stt_base_url=f"http://127.0.0.1:{server.server_port}/v1", stt_api_key="", stt_model="whisper-test")
    yield seen
    server.shutdown()


CLIP = b"\x1aE\xdf\xa3" + b"\x00" * 4000  # a webm header and some silence


def test_off_by_default(base, customer):
    c = customer()
    assert httpx.get(f"{base}/api/voice/status").json() == {"transcription": False}
    r = httpx.post(f"{base}/api/voice/transcribe", headers=c.headers, files={"audio": ("a.webm", CLIP, "audio/webm")})
    assert r.status_code == 503 and r.json()["error"]["code"] == "VOICE_OFF"


def test_transcribes_through_the_configured_endpoint(base, customer, whisper):
    c = customer()
    assert httpx.get(f"{base}/api/voice/status").json() == {"transcription": True}
    r = httpx.post(f"{base}/api/voice/transcribe", headers=c.headers, files={"audio": ("a.webm", CLIP, "audio/webm")}, data={"language": "kn"})
    assert r.status_code == 200 and r.json() == {"text": "masala dosa, two please"}
    sent = whisper[0]
    assert b"whisper-test" in sent and b'name="language"' in sent and b"kn" in sent and b"masala dosa" in sent  # model, language and food-word hint


def test_needs_a_customer_and_real_audio(base, customer, whisper):
    assert httpx.post(f"{base}/api/voice/transcribe", files={"audio": ("a.webm", CLIP, "audio/webm")}).status_code == 401
    c = customer()
    tiny = httpx.post(f"{base}/api/voice/transcribe", headers=c.headers, files={"audio": ("a.webm", b"x" * 10, "audio/webm")})
    assert tiny.status_code == 422
    text = httpx.post(f"{base}/api/voice/transcribe", headers=c.headers, files={"audio": ("a.txt", CLIP, "text/plain")})
    assert text.status_code == 415 and whisper == []
