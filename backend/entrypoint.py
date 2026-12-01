"""Production container entrypoint for HelperAI.

Handles database migrations, multi-port Railway compatibility (ensuring both 8000
and Railway's injected $PORT are serviced), and launching Uvicorn.
"""

import os
import select
import socket
import subprocess
import sys
import threading
import time


def run_migrations() -> None:
    """Run Alembic database migrations."""
    print("Running database migrations via Alembic...")
    subprocess.run(["alembic", "upgrade", "head"], check=True)
    print("Database migrations applied successfully.")


def forward_stream(source: socket.socket, destination: socket.socket) -> None:
    """Bi-directionally pipe traffic between two sockets."""
    try:
        while True:
            r, _, _ = select.select([source, destination], [], [], 60)
            if not r:
                continue
            if source in r:
                data = source.recv(8192)
                if not data:
                    break
                destination.sendall(data)
            if destination in r:
                data = destination.recv(8192)
                if not data:
                    break
                source.sendall(data)
    except Exception:
        pass
    finally:
        try:
            source.close()
        except Exception:
            pass
        try:
            destination.close()
        except Exception:
            pass


def start_port_bridge(listen_port: int, target_port: int) -> None:
    """Listen on listen_port and bridge all connections to target_port."""
    def connect_with_retry() -> socket.socket:
        deadline = time.monotonic() + 5.0
        last_exc: Exception | None = None
        while time.monotonic() < deadline:
            target_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                target_sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                target_sock.connect(("127.0.0.1", target_port))
                return target_sock
            except Exception as exc:
                last_exc = exc
                target_sock.close()
                time.sleep(0.15)
        raise last_exc or ConnectionRefusedError("Target port unavailable")

    def bridge_worker():
        try:
            server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            server.bind(("0.0.0.0", listen_port))
            server.listen(128)
            print(f"[PortBridge] Listening on 0.0.0.0:{listen_port} -> forwarding to 127.0.0.1:{target_port}")
            while True:
                client_sock, _ = server.accept()
                try:
                    client_sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                    target_sock = connect_with_retry()
                    t = threading.Thread(
                        target=forward_stream,
                        args=(client_sock, target_sock),
                        daemon=True,
                    )
                    t.start()
                except Exception:
                    client_sock.close()
        except Exception as exc:
            print(f"[PortBridge] Notice: Could not bind port {listen_port} ({exc}).")

    thread = threading.Thread(target=bridge_worker, daemon=True)
    thread.start()


def main() -> None:
    run_migrations()

    raw_port = os.environ.get("PORT", "8000").strip()
    try:
        target_port = int(raw_port)
    except ValueError:
        target_port = 8000

    # Ensure BOTH port 8000 and target_port accept traffic
    # Railway Networking defaults to mapping to port 8000, while Railway's platform may inject a dynamic PORT.
    if target_port != 8000:
        start_port_bridge(listen_port=8000, target_port=target_port)

    import uvicorn
    print(f"Starting HelperAI Uvicorn server on 0.0.0.0:{target_port}...")
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=target_port,
        log_level="info",
        timeout_keep_alive=65,
    )


if __name__ == "__main__":
    main()
