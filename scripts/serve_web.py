"""Serve the repo root on localhost so the web kit player can read kits/ and data/.

Run:  uv run python scripts/serve_web.py [--port 8000]   then open the printed URL.
Only listens on 127.0.0.1; it is for local use, not for publishing.
"""

import argparse
import functools
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
PLAYER_PATH = "/web/player/"
HOST = "127.0.0.1"


class RepoHandler(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript",
                      ".mjs": "text/javascript", ".yaml": "text/plain; charset=utf-8"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Serve the nordwire web kit player locally.")
    parser.add_argument("--port", type=int, default=8000, help="port on 127.0.0.1 (default 8000)")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    handler = functools.partial(RepoHandler, directory=str(REPO_ROOT))
    with ThreadingHTTPServer((HOST, args.port), handler) as server:
        print(f"kit player: http://{HOST}:{args.port}{PLAYER_PATH}  (Ctrl+C to stop)")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
