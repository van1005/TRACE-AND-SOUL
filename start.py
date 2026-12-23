"""Start the local application with a browser on an available loopback port."""
import socket
import threading
import time
import webbrowser

import uvicorn

from app import app


def open_when_ready(server, url):
    for _ in range(150):
        if server.started:
            print("TRACE & SOUL", url)
            webbrowser.open_new_tab(url)
            break
        time.sleep(0.1)


if __name__ == "__main__":
    host = "127.0.0.1"
    with socket.socket() as sock:
        try:
            sock.bind((host, 8000))
        except OSError:
            sock.bind((host, 0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, host=host, port=port,
                                               proxy_headers=False))
        threading.Thread(target=open_when_ready, args=(server, f"http://{host}:{port}/"),
                         daemon=True).start()
        server.run(sockets=[sock])
