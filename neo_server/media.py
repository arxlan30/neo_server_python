from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote

import httpx

from google.cloud.firestore_v1 import Increment, SERVER_TIMESTAMP

from neo_server.chat import (
    _message_preview,
    _resolve_chat_id,
    _to_firestore_message_type,
)
from neo_server.config import Settings
from neo_server.firebase_client import bucket, db
from neo_server.supabase_storage import upload_bytes as supabase_upload

log = logging.getLogger("neo_server.media")


async def _read_form_text(part: Any) -> str:
    if hasattr(part, "read"):
        raw = await part.read()
        if isinstance(raw, bytes):
            return raw.decode("utf-8")
        return str(raw)
    return str(part)


async def handle_upload_chat(
    settings: Settings,
    upload_file: Any,
    data_part: Any,
) -> str:
    try:
        data_json = await _read_form_text(data_part)
        body = json.loads(data_json)
    except json.JSONDecodeError:
        return json.dumps({"ok": False, "error": "invalid data JSON"})

    message = body.get("message")
    sender = body.get("sender") or {}
    receiver = body.get("receiver") or {}
    sender_id = str(sender.get("id", "")).strip()
    receiver_id = str(receiver.get("id", "")).strip()
    chat_id = str(body.get("chatId", "")).strip()

    chat_id = _resolve_chat_id(settings, chat_id, sender_id, receiver_id) or ""

    if not message:
        return json.dumps({"ok": False, "error": "missing message"})

    conv_ref = db().collection(settings.conversations_collection).document(chat_id or None)

    if not chat_id:
        chat_id = conv_ref.id
        conv_ref.set(
            {
                "chatId": chat_id,
                "participantIds": [sender_id, receiver_id],
                "participants": [
                    {
                        "id": sender_id,
                        "name": str(sender.get("name", "")),
                        "image": str(sender.get("image", "")),
                    },
                    {
                        "id": receiver_id,
                        "name": str(receiver.get("name", "")),
                        "image": str(receiver.get("image", "")),
                    },
                ],
                "lastMessage": "",
                "lastMessageTimestamp": SERVER_TIMESTAMP,
                "unreadCount": {sender_id: 0, receiver_id: 0},
            }
        )

    file_bytes = await upload_file.read()
    filename = getattr(upload_file, "filename", None) or "upload.bin"
    content_type = getattr(upload_file, "content_type", None) or "application/octet-stream"
    message_id = str(message.get("messageId") or uuid.uuid4())
    storage_path = f"chat_media/{chat_id}/{message_id}/{filename}"

    if settings.storage_backend == "supabase":
        media_url = supabase_upload(settings, storage_path, file_bytes, content_type)
    else:
        media_url = _upload_firebase(settings, storage_path, file_bytes, content_type)

    inner = message.get("message") or {}
    if isinstance(inner, dict):
        inner = {**inner, "uri": media_url}
        message = {**message, "message": inner}

    msg_type = _to_firestore_message_type(str(message.get("type") or "file"))
    stored = {
        "messageId": message_id,
        "senderId": str(message.get("senderId") or sender_id),
        "receiverId": str(message.get("receiverId") or receiver_id),
        "message": inner,
        "timestamp": SERVER_TIMESTAMP,
        "type": msg_type,
        "status": str(message.get("status") or "sent"),
    }

    conv_ref = db().collection(settings.conversations_collection).document(chat_id)
    conv_ref.set(
        {
            "chatId": chat_id,
            "participantIds": [sender_id, receiver_id],
            "participants": [
                {
                    "id": sender_id,
                    "name": str(sender.get("name", "")),
                    "image": str(sender.get("image", "")),
                },
                {
                    "id": receiver_id,
                    "name": str(receiver.get("name", "")),
                    "image": str(receiver.get("image", "")),
                },
            ],
            "lastMessage": _message_preview(message, msg_type),
            "lastMessageTimestamp": SERVER_TIMESTAMP,
            "unreadCount": {receiver_id: Increment(1), sender_id: 0},
        },
        merge=True,
    )
    conv_ref.collection(settings.messages_subcollection).document(message_id).set(stored)

    log.info("Uploaded media chatId=%s backend=%s", chat_id, settings.storage_backend)
    return json.dumps({"ok": True, "url": media_url})


def _upload_firebase(
    settings: Settings, storage_path: str, file_bytes: bytes, content_type: str
) -> str:
    blob = bucket().blob(storage_path)
    download_token = str(uuid.uuid4())
    blob.metadata = {"firebaseStorageDownloadTokens": download_token}
    blob.upload_from_string(file_bytes, content_type=content_type)
    return (
        f"https://firebasestorage.googleapis.com/v0/b/{bucket().name}/o/"
        f"{quote(storage_path, safe='')}?alt=media&token={download_token}"
    )


async def fetch_media(url: str) -> tuple[bytes, str]:
    if not url:
        raise ValueError("missing url")

    client = _http_client()
    response = await client.get(url)
    response.raise_for_status()
    content_type = response.headers.get("content-type", "application/octet-stream")
    return response.content, content_type


_http: httpx.AsyncClient | None = None


def _http_client() -> httpx.AsyncClient:
    global _http
    if _http is None:
        _http = httpx.AsyncClient(
            timeout=30.0,
            follow_redirects=True,
            limits=httpx.Limits(max_connections=32, max_keepalive_connections=16),
        )
    return _http
