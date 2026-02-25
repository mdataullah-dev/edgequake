"""FastAPI app factory (stub until STEP 4)."""
from fastapi import FastAPI


def create_app() -> FastAPI:
    """Create the EdgeQuake FastAPI application. Full implementation in STEP 4."""
    app = FastAPI(
        title="EdgeQuake API",
        description="RAG backend — Python port (1:1 with Rust)",
        version="0.1.0",
    )

    @app.get("/health")
    async def health() -> dict:
        return {"status": "ok", "version": "0.1.0"}

    return app
