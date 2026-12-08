"""The `nordwire` entry point: `nordwire mcp` reaches the MCP server, everything else the CLI."""

import pytest

from nordwire import __main__ as entry


def test_mcp_goes_to_the_mcp_server(capsys):
    with pytest.raises(SystemExit):
        entry.main(["mcp", "--help"])
    assert "nordwire-mcp" in capsys.readouterr().out


def test_other_commands_go_to_the_cli(capsys):
    with pytest.raises(SystemExit):
        entry.main(["kits", "--help"])
    assert "--style" in capsys.readouterr().out


def test_mcp_server_takes_the_arguments_after_mcp(monkeypatch):
    seen = []
    monkeypatch.setattr(entry.mcp_server, "main", seen.append)
    entry.main(["mcp", "--config", "my.yaml"])
    assert seen == [["--config", "my.yaml"]]
