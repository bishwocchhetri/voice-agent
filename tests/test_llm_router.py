import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from voice_agent.router import Router
from voice_agent.router.llm import parse_proposal
from voice_agent.tools.builtin import register_builtin_tools
from voice_agent.tools.registry import ToolRegistry


class FakeOllama:
    """Local HTTP server that answers like Ollama's /api/chat."""

    def __init__(self):
        self.reply = json.dumps({"tool": "volume", "args": {"action": "up"}})
        self.requests: list[dict] = []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers["Content-Length"])
                fake.requests.append(json.loads(self.rfile.read(length)))
                payload = json.dumps(
                    {"message": {"role": "assistant", "content": fake.reply}}
                ).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()


@pytest.fixture
def ollama():
    fake = FakeOllama()
    yield fake
    fake.close()


def make_router(make_config, port, enabled=True):
    config = make_config(
        {"llm": {"enabled": enabled, "base_url": f"http://127.0.0.1:{port}", "model": "test-model"}}
    )
    registry = ToolRegistry()
    register_builtin_tools(registry, config)
    return Router(config, registry.specs())


def test_llm_proposes_tool_call(make_config, ollama):
    route = make_router(make_config, ollama.port).route("make it louder")
    assert route is not None
    assert route.tool == "volume"
    assert route.args == {"action": "up"}
    assert route.source == "llm"


def test_rules_run_before_the_llm(make_config, ollama):
    route = make_router(make_config, ollama.port).route("volume up")
    assert route is not None
    assert route.source == "rules"
    assert ollama.requests == []  # the LLM was never asked


def test_llm_disabled_means_rules_only(make_config, ollama):
    route = make_router(make_config, ollama.port, enabled=False).route("make it louder")
    assert route is None
    assert ollama.requests == []


def test_malformed_model_output_is_ignored(make_config, ollama):
    ollama.reply = "sure! I will turn the volume up"
    assert make_router(make_config, ollama.port).route("make it louder") is None


def test_unknown_tool_is_ignored(make_config, ollama):
    ollama.reply = json.dumps({"tool": "format_disk", "args": {}})
    assert make_router(make_config, ollama.port).route("make it louder") is None


def test_none_tool_is_ignored(make_config, ollama):
    ollama.reply = json.dumps({"tool": "none", "args": {}})
    assert make_router(make_config, ollama.port).route("make it louder") is None


def test_args_must_be_an_object(make_config, ollama):
    ollama.reply = json.dumps({"tool": "volume", "args": ["up"]})
    assert make_router(make_config, ollama.port).route("make it louder") is None


def test_ollama_down_is_graceful(make_config):
    # Nothing listens on this port: behave like "not understood", no crash.
    assert make_router(make_config, 1, enabled=True).route("make it louder") is None


def test_request_is_constrained_and_short(make_config, ollama):
    make_router(make_config, ollama.port).route("make it louder")
    request = ollama.requests[0]
    assert request["model"] == "test-model"
    assert request["stream"] is False
    assert request["options"]["temperature"] == 0
    tool_schema = request["format"]["properties"]["tool"]
    assert "volume" in tool_schema["enum"]
    assert "none" in tool_schema["enum"]
    system = request["messages"][0]["content"]
    assert "volume(" in system  # compact tool list
    assert request["messages"][1] == {"role": "user", "content": "make it louder"}


def test_parse_proposal_rejects_garbage():
    names = {"volume"}
    assert parse_proposal("", names) is None
    assert parse_proposal("[]", names) is None
    assert parse_proposal('{"tool": 5, "args": {}}', names) is None
    assert parse_proposal('{"tool": "volume"}', names) == ("volume", {})
    assert parse_proposal('{"tool": "volume", "args": {"action": "up"}}', names) == (
        "volume",
        {"action": "up"},
    )
