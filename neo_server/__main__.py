"""Run with: python -m neo_server"""

from __future__ import annotations

import os

# gRPC c-ares DNS fails on some macOS networks ("Misformatted DNS reply").
os.environ.setdefault("GRPC_DNS_RESOLVER", "native")

import uvicorn

from neo_server.config import get_settings


def main() -> None:
    settings = get_settings()
    uvicorn.run(
        "neo_server.app:app",
        host=settings.host,
        port=settings.port,
        reload=False,
        log_level="info",
    )


if __name__ == "__main__":
    main()
