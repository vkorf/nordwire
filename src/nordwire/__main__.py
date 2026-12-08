"""The `nordwire` command: `nordwire mcp` starts the MCP server, every other command is the CLI.

One entry point, so `uvx nordwire mcp` runs the server straight from PyPI (how MCP registries launch it).
"""

import sys

from nordwire import cli, mcp_server


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args[:1] == ["mcp"]:
        mcp_server.main(args[1:])
        return 0
    return cli.main(args)


if __name__ == "__main__":
    sys.exit(main())
