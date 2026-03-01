"""Entry point for `python -m edgequake` (1:1 with Rust main.rs env: HOST, PORT)."""
import os
import sys
from edgequake.api.app import create_app
import uvicorn


def main() -> None:
    app = create_app()
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "8080"))
    try:
        uvicorn.run(app, host=host, port=port)
    except OSError as e:
        if e.errno == 10048 or "address already in use" in str(e).lower():
            print(
                f"Error: Port {port} is already in use. Use another port, e.g.:\n"
                f"  set PORT=8081 && python -m edgequake\n"
                f"  or: python -m uvicorn edgequake.api.app:create_app --factory --host {host} --port 8081",
                file=sys.stderr,
            )
        raise


if __name__ == "__main__":
    main()
