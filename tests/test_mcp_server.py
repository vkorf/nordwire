"""The nordwire MCP server against the fake MIDI backend: its tools, instructions and resources."""

import asyncio
import json

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from conftest import NORD_PORT, OTHER_PORT
from nordwire.cli import Backends, Operations
from nordwire.config import NordConfig
from nordwire.kit import KIT_SCHEMA_JSON, select_messages
from nordwire.mcp_server import INSTRUCTIONS, build_parser, build_server
from nordwire.messages import control_change

TOOLS = ["list_ports", "status", "find_params", "describe_param", "kit_schema", "list_kits", "show_kit",
         "check_kit", "select_kit", "apply_kit", "set_param", "mutate_kit", "play_pads", "audition", "balance_kit",
         "listen", "learn", "play_pattern", "follow_pattern", "export_midi", "sysex_receive", "sysex_send", "panic"]
RESOURCES = {"nordwire://schema/kit", "nordwire://schema/pattern", "nordwire://docs/kit-design"}
INLINE_KIT = "name: inline\nchannels:\n  1:\n    tone pitch: 40\n"


def no_sleep(seconds: float) -> None:
    pass


@pytest.fixture
def server(config, io, params):
    return build_server(Operations(config, Backends(io=io, sleep=no_sleep), params))


def tools_of(server) -> list:
    return asyncio.run(server.list_tools())


def call(server, name: str, **arguments) -> dict:
    result = asyncio.run(server.call_tool(name, arguments))
    return json.loads(result.content[0].text)


def test_server_offers_exactly_the_planned_tools(server):
    assert sorted(tool.name for tool in tools_of(server)) == sorted(TOOLS)


@pytest.mark.parametrize("name", TOOLS)
def test_every_tool_says_what_it_does_to_the_hardware(server, name):
    tool = next(tool for tool in tools_of(server) if tool.name == name)
    assert "Hardware effect:" in tool.description


def test_instructions_are_five_lines():
    assert len(INSTRUCTIONS.splitlines()) == 5


@pytest.mark.parametrize("topic", ["channel", "pads", "STORE KIT", "output-only"])
def test_instructions_explain(topic):
    assert topic in INSTRUCTIONS


def test_resources_are_the_schemas_and_kit_design(server):
    assert {str(resource.uri) for resource in asyncio.run(server.list_resources())} == RESOURCES


def test_kit_schema_resource_is_the_schema_file(server):
    contents = asyncio.run(server.read_resource("nordwire://schema/kit"))
    assert next(iter(contents)).content == KIT_SCHEMA_JSON.read_text()


def test_list_ports_shows_the_fake_ports(server):
    assert call(server, "list_ports")["outputs"] == [OTHER_PORT, NORD_PORT]


def test_find_params_searches_the_table(server):
    assert [param["name"] for param in call(server, "find_params", query="tone pitch")["params"]] == ["tone pitch"]


def test_select_kit_sends_the_slot(server, io):
    call(server, "select_kit", address="E1")
    assert io.sent[NORD_PORT] == select_messages("E1", 10)


def test_apply_kit_takes_inline_yaml(server, io):
    call(server, "apply_kit", kit=INLINE_KIT)
    assert io.sent[NORD_PORT] == [control_change(10, 70, 0), control_change(10, 31, 40)]


def test_check_kit_reports_problems(server):
    result = call(server, "check_kit", kit="name: bad\nchannels:\n  2:\n    tone pitch: 900\n")
    assert result["valid"] is False


def test_user_errors_become_tool_errors(server):
    with pytest.raises(ToolError, match="A1 .. H50"):
        call(server, "select_kit", address="Z9")


def test_device_errors_list_the_ports(params, io):
    server = build_server(Operations(NordConfig(), Backends(io=io), params))
    with pytest.raises(ToolError, match=f"MIDI outputs: {OTHER_PORT}, {NORD_PORT}"):
        call(server, "panic")


def test_server_command_has_help():
    with pytest.raises(SystemExit) as exit_info:
        build_parser().parse_args(["--help"])
    assert exit_info.value.code == 0
