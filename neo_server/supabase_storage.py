from __future__ import annotations

import logging
import re
from typing import TYPE_CHECKING

from supabase import Client, create_client

if TYPE_CHECKING:
    from neo_server.config import Settings

log = logging.getLogger("neo_server.supabase")

_client: Client | None = None


def get_client(settings: Settings) -> Client:
    global _client
    if _client is None:
        if not settings.supabase_url or not settings.supabase_service_key:
            raise RuntimeError(
                "Supabase not configured. Set SUPABASE_URL and SUPABASE_SERVICE_KEY in server/.env"
            )
        _client = create_client(settings.supabase_url, settings.supabase_service_key)
        log.info("Supabase storage ready (bucket=%s)", settings.supabase_bucket)
    return _client


def _safe_path(path: str) -> str:
    return re.sub(r"[^\w\.\-/]+", "_", path).strip("/")


def upload_bytes(
    settings: Settings,
    storage_path: str,
    data: bytes,
    content_type: str,
) -> str:
    """Upload to Supabase Storage and return a public URL."""
    client = get_client(settings)
    bucket = settings.supabase_bucket
    path = _safe_path(storage_path)

    try:
        client.storage.from_(bucket).upload(
            path,
            data,
            file_options={
                "content-type": content_type,
                "upsert": "true",
            },
        )
    except Exception as exc:
        log.error(
            "Supabase upload failed (bucket=%s, path=%s): %s",
            bucket,
            path,
            exc,
        )
        raise

    public_url = client.storage.from_(bucket).get_public_url(path)
    log.info("Supabase upload ok: %s", path)
    return public_url
