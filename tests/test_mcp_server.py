"""`python -m ocp_viewer_core.mcp` over stdio, as an agent CLI starts it.

Skipped without the `mcp` extra. Speaks raw JSON-RPC, one message per line, so
the test also proves the stream carries nothing but protocol: every line read
must parse.
"""

import json
import socket
import subprocess
import sys

import pytest

pytest.importorskip("mcp.server.mcpserver")

TOOLS = {
    "list_viewers",
    "measure",
    "guide",
    "get_view",
    "get_selection",
    "highlight",
    "select",
    "clear_selection",
    "set_view",
    "restore_view",
    "render",
    "scene",
}


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(name="server")
def _server():
    process = subprocess.Popen(
        [sys.executable, "-m", "ocp_viewer_core.mcp", "--port", str(free_port())],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    wire_in, wire_out = process.stdin, process.stdout
    assert wire_in is not None and wire_out is not None

    def call(method, params=None, id_=None):
        message = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            message["params"] = params
        if id_ is not None:
            message["id"] = id_
        wire_in.write(json.dumps(message) + "\n")
        wire_in.flush()
        if id_ is None:
            return None
        return json.loads(wire_out.readline())

    answer = call(
        "initialize",
        {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "test", "version": "0"}},
        id_=1,
    )
    call("notifications/initialized")
    yield call, answer
    wire_in.close()
    process.wait(timeout=10)


def test_the_server_starts_and_states_its_instructions(server):
    _, answer = server
    result = answer["result"]
    assert result["serverInfo"]["name"] == "ocp-viewer"
    assert "get_selection" in result["instructions"]
    # Claude Code cuts server instructions at 4,096 characters.
    assert len(result["instructions"]) <= 4096


def test_the_viewer_tools_are_listed_with_descriptions(server):
    call, _ = server
    tools = call("tools/list", id_=2)["result"]["tools"]
    assert {t["name"] for t in tools} == TOOLS
    for tool in tools:
        assert len(tool["description"]) > 40, tool["name"]
        # Claude Code also cuts a tool description loaded upfront at 4,096.
        assert len(tool["description"]) <= 4096, tool["name"]


def test_no_viewer_is_an_error_the_agent_can_read(server):
    call, _ = server
    result = call("tools/call", {"name": "get_selection", "arguments": {}}, id_=3)["result"]
    assert result["isError"] is True
    assert "No viewer answers on port" in result["content"][0]["text"]
