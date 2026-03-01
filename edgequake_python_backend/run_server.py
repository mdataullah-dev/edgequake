#!/usr/bin/env python3
"""Start EdgeQuake API server on the first available port (8080, 8081, 8765)."""
import socket
import sys
from dotenv import load_dotenv
load_dotenv()


def is_port_free(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind((host, port))
            return True
        except OSError:
            return False


def main() -> None:
    host = "127.0.0.1"
    for port in (8080, 8081, 8765):
        if is_port_free(host, port):
            print(f"Starting EdgeQuake API on http://{host}:{port}")
            print(f"  Health: http://{host}:{port}/health")
            print(f"  Docs:   http://{host}:{port}/docs")
            print("Press Ctrl+C to stop.\n")
            import uvicorn
            from edgequake.api.app import create_app
            uvicorn.run(create_app(), host=host, port=port)
            return
    print("Error: Ports 8080, 8081, 8765 are all in use.", file=sys.stderr)
    print("Free one or set PORT=9999 and run: python -m uvicorn edgequake.api.app:create_app --factory --host 127.0.0.1 --port 9999", file=sys.stderr)
    sys.exit(1)


if __name__ == "__main__":
    main()
