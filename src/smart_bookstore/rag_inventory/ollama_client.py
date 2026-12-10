"""Talk to the Ollama server running on this machine (design 1.7, UC-12).

Only the local server is contacted, at http://127.0.0.1:11434 by default, so no question or
document ever leaves the computer. Any failure (server not running, model not pulled, timeout,
bad reply) raises `OllamaUnavailable`, so callers can fall back to an offline answer.
"""

import json
import urllib.error
import urllib.request
from typing import Any

DEFAULT_URL = "http://127.0.0.1:11434"
EMBED_MODEL = "nomic-embed-text"
CHAT_MODEL = "llama3.2:3b"


class OllamaUnavailable(Exception):
    """The local Ollama server could not give an answer."""


class OllamaClient:
    """Embed text and generate answers with locally pulled Ollama models."""

    def __init__(
        self,
        base_url: str = DEFAULT_URL,
        embed_model: str = EMBED_MODEL,
        chat_model: str = CHAT_MODEL,
        timeout: float = 120,
    ) -> None:
        self.embed_model = embed_model
        self.chat_model = chat_model
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        # No proxy handler: a system proxy must never see a request meant for this machine.
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def embed(self, text: str) -> list[float]:
        """Return the embedding vector for `text`."""
        reply = self._call("/api/embed", {"model": self.embed_model, "input": text})
        try:
            vector = reply["embeddings"][0]
        except (KeyError, IndexError, TypeError) as err:
            raise OllamaUnavailable("Ollama returned no embedding.") from err
        return [float(x) for x in vector]

    def generate(self, prompt: str) -> str:
        """Return the chat model's complete answer to `prompt`."""
        reply = self._call(
            "/api/generate", {"model": self.chat_model, "prompt": prompt, "stream": False}
        )
        answer = reply.get("response")
        if not isinstance(answer, str):
            raise OllamaUnavailable("Ollama returned no answer.")
        return answer.strip()

    def is_available(self) -> bool:
        """Return True if the server is running and both models are pulled."""
        try:
            reply = self._call("/api/tags", None, timeout=3)
            names = {m["name"] for m in reply.get("models", [])}
        except (OllamaUnavailable, KeyError, TypeError):
            return False
        return all(_has_model(names, model) for model in (self.embed_model, self.chat_model))

    def _call(
        self, path: str, body: dict[str, Any] | None, timeout: float | None = None
    ) -> dict[str, Any]:
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(
            self._base_url + path, data=data, headers={"Content-Type": "application/json"}
        )
        try:
            with self._opener.open(request, timeout=timeout or self._timeout) as response:
                reply = json.load(response)
        except urllib.error.HTTPError as err:
            raise OllamaUnavailable(_http_error_message(err)) from err
        except (OSError, ValueError) as err:  # URLError and timeouts are OSErrors
            raise OllamaUnavailable("The local Ollama server is not running.") from err
        if not isinstance(reply, dict):
            raise OllamaUnavailable("Ollama sent a reply that could not be read.")
        return reply


def _has_model(names: set[str], model: str) -> bool:
    """Match "nomic-embed-text" to "nomic-embed-text:latest", as Ollama does."""
    return model in names or (":" not in model and f"{model}:latest" in names)


def _http_error_message(err: urllib.error.HTTPError) -> str:
    try:
        detail = json.load(err).get("error", "")
    except (OSError, ValueError, AttributeError):
        detail = ""
    return f"Ollama refused the request: {detail or err.reason}"
