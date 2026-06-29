from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import PlainTextResponse, Response

from neo_server.chat import handle_chat
from neo_server.config import get_settings
from neo_server.firebase_client import init_firebase
from neo_server.login import handle_login
from neo_server.media import fetch_media, handle_upload_chat

log = logging.getLogger("neo_server")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="Neo One Server", version="1.0.0")
    app.add_middleware(GZipMiddleware, minimum_size=512)

    @app.on_event("startup")
    async def startup() -> None:
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            datefmt="%H:%M:%S",
        )
        init_firebase(settings)
        log.info(
            "Neo server on http://%s:%s (storage=%s)",
            settings.host,
            settings.port,
            settings.storage_backend,
        )

    @app.get("/receive")
    async def receive() -> PlainTextResponse:
        """Reachability probe used by the modem health check."""
        return PlainTextResponse("ok")

    @app.get("/health")
    async def health() -> PlainTextResponse:
        return PlainTextResponse("ok")

    @app.post("/send")
    async def send_login(request: Request) -> PlainTextResponse:
        body: dict[str, Any] = await request.json()
        log.info("POST /send neo_id=%s", body.get("neo_id"))
        result = handle_login(settings, body)
        return PlainTextResponse(result)

    @app.post("/chat")
    async def chat(request: Request) -> PlainTextResponse:
        body: dict[str, Any] = await request.json()
        log.info(
            "POST /chat %s %s chatId=%s",
            body.get("request_type"),
            body.get("data_type"),
            body.get("chatId"),
        )
        result = handle_chat(settings, body)
        return PlainTextResponse(result)

    @app.post("/uploadChat")
    async def upload_chat(request: Request) -> PlainTextResponse:
        form = await request.form()
        upload_file = form.get("file")
        data_part = form.get("data")

        if upload_file is None or data_part is None:
            log.warning(
                "POST /uploadChat 422 — form keys: %s",
                list(form.keys()),
            )
            raise HTTPException(
                status_code=400,
                detail="multipart must include 'file' and 'data' parts",
            )

        log.info(
            "POST /uploadChat file=%s",
            getattr(upload_file, "filename", "?"),
        )
        result = await handle_upload_chat(settings, upload_file, data_part)
        return PlainTextResponse(result)

    @app.get("/media")
    async def media(url: str = "") -> Response:
        log.info("GET /media url=%s", url[:120])
        content, content_type = await fetch_media(url)
        return Response(content=content, media_type=content_type)

    return app


app = create_app()
