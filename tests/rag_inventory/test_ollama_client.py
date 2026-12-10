import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import ClassVar

import pytest

from smart_bookstore.rag_inventory import OllamaClient, OllamaUnavailable


class FakeServer(BaseHTTPRequestHandler):
    """Answers like Ollama. `replies` maps a path to (status, JSON body)."""

    replies: ClassVar[dict] = {}
    requests: ClassVar[list] = []

    def _reply(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length)) if length else None
        FakeServer.requests.append((self.path, body))
        status, reply = FakeServer.replies[self.path]
        data = json.dumps(reply).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    do_GET = do_POST = _reply

    def log_message(self, *args):
        pass


@pytest.fixture
def server():
    FakeServer.replies = {}
    FakeServer.requests = []
    httpd = HTTPServer(("127.0.0.1", 0), FakeServer)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


def test_embed_and_generate_send_the_right_requests(server):
    FakeServer.replies = {
        "/api/embed": (200, {"embeddings": [[1, 2.5]]}),
        "/api/generate": (200, {"response": "  Hello.\n"}),
    }
    client = OllamaClient(server, embed_model="e", chat_model="c")

    assert client.embed("hi") == [1.0, 2.5]
    assert client.generate("say hi") == "Hello."
    assert FakeServer.requests == [
        ("/api/embed", {"model": "e", "input": "hi"}),
        ("/api/generate", {"model": "c", "prompt": "say hi", "stream": False}),
    ]


@pytest.mark.parametrize(
    ("models", "available"),
    [
        (["nomic-embed-text:latest", "llama3.2:3b"], True),
        (["nomic-embed-text:latest"], False),
        (["nomic-embed-text:v1.5", "llama3.2:3b"], False),
    ],
)
def test_is_available_needs_both_models(server, models, available):
    FakeServer.replies = {"/api/tags": (200, {"models": [{"name": m} for m in models]})}
    assert OllamaClient(server).is_available() is available


def test_http_error_is_reported_with_ollamas_message(server):
    FakeServer.replies = {"/api/generate": (404, {"error": "model 'c' not found"})}
    with pytest.raises(OllamaUnavailable, match="model 'c' not found"):
        OllamaClient(server, chat_model="c").generate("hi")


@pytest.mark.parametrize("reply", [{}, {"embeddings": []}, ["not", "a", "dict"]])
def test_bad_embed_reply_raises(server, reply):
    FakeServer.replies = {"/api/embed": (200, reply)}
    with pytest.raises(OllamaUnavailable):
        OllamaClient(server).embed("hi")


def test_server_not_running_raises_and_is_not_available():
    client = OllamaClient("http://127.0.0.1:9", timeout=2)
    with pytest.raises(OllamaUnavailable, match="not running"):
        client.generate("hi")
    assert client.is_available() is False
