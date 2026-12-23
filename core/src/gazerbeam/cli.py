import argparse
import threading
import webbrowser

import uvicorn

from gazerbeam.main import app


def main(argv: list[str] | None = None) -> None:
    """Start the server and open the app. Projects are created in the app."""
    parser = argparse.ArgumentParser(
        prog="gazerbeam", description="Serve Gazerbeam on this machine."
    )
    parser.add_argument("--port", type=int, default=8080, help="default 8080")
    parser.add_argument("--no-browser", action="store_true", help="do not open it")
    args = parser.parse_args(argv)
    url = f"http://127.0.0.1:{args.port}"
    if not args.no_browser:
        threading.Timer(1.0, webbrowser.open, [url]).start()
    uvicorn.run(app, host="127.0.0.1", port=args.port)
