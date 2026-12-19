"""Serve the local dashboard in a single process on this computer."""
from pathlib import Path
import socket
import sys
import threading
import time
import webbrowser

import uvicorn

HOST = "127.0.0.1"
PORT = 8765
URL = f"http://{HOST}:{PORT}/"


def open_when_ready(server):
    for _ in range(150):
        if server.started:
            webbrowser.open(URL)
            return
        time.sleep(.1)


def main():
    if not (Path(__file__).parent / "frontend/dist/index.html").exists():
        sys.exit("Build the interface first with npm.cmd --prefix frontend run build")
    print(f"CDPR room monitor   {URL}   Press Ctrl+C to stop.", flush=True)
    with socket.socket() as listener:
        try:
            listener.bind((HOST, PORT))
        except OSError:
            sys.exit(f"Port {PORT} is busy. If CDPR is already running, open {URL}")
        config = uvicorn.Config("backend.server:app", host=HOST, port=PORT, access_log=False)
        server = uvicorn.Server(config)
        if "--no-browser" not in sys.argv:
            threading.Thread(target=open_when_ready, args=(server,), daemon=True).start()
        server.run(sockets=[listener])


if __name__ == "__main__":
    main()
