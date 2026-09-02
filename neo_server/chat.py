from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from google.cloud.firestore_v1 import Increment, SERVER_TIMESTAMP
from google.cloud.firestore_v1.base_query import FieldFilter

from neo_server.config import Settings
from neo_server.firebase_client import db, get_user_doc
from neo_server.util import iso_timestamp, user_doc_to_json

log = logging.getLogger("neo_server.chat")


def _normalize_message_type(raw: str) -> str:
    value = str(raw or "text")
    if value.startswith("MessageType."):
        return value.split(".", 1)[1]
    return value


def _to_firestore_message_type(app_type: str) -> str:
    value = _normalize_message_type(app_type)
    return f"MessageType.{value}"


def _find_chat_between_users(
    settings: Settings, user_a: str, user_b: str
) -> str | None:
    """Return existing chat document id for two participants."""
    for doc in (
        db()
        .collection(settings.conversations_collection)
        .where(filter=FieldFilter("participantIds", "array_contains", user_a))
        .stream()
    ):
        participant_ids = list((doc.to_dict() or {}).get("participantIds") or [])
        if user_b in participant_ids:
            data = doc.to_dict() or {}
            return str(data.get("chatId") or doc.id)
    return None


def _resolve_chat_id(
    settings: Settings,
    chat_id: str,
    sender_id: str,
    receiver_id: str,
) -> str | None:
    if chat_id:
        return chat_id
    if sender_id and receiver_id:
        return _find_chat_between_users(settings, sender_id, receiver_id)
    return None


def _serialize_conversation(doc_id: str, data: dict[str, Any]) -> dict[str, Any]:
    ts = data.get("lastMessageTimestamp")
    if hasattr(ts, "isoformat"):
        ts_str = ts.isoformat()
    elif isinstance(ts, str):
        ts_str = ts
    else:
        ts_str = datetime.now(timezone.utc).isoformat()

    return {
        "chatId": data.get("chatId") or doc_id,
        "participants": list(data.get("participants") or []),
        "participantIds": list(data.get("participantIds") or []),
        "lastMessage": str(data.get("lastMessage", "")),
        "lastMessageTimestamp": ts_str,
        "unreadCount": dict(data.get("unreadCount") or {}),
    }


def _serialize_message(data: dict[str, Any]) -> dict[str, Any]:
    ts = data.get("timestamp")
    ts_iso = iso_timestamp(ts) if ts is not None else datetime.now(timezone.utc).isoformat()

    # Determine authoritative millisecond timestamp from server timestamp
    ts_millis: int | None = None
    if hasattr(ts, "timestamp"):
        ts_millis = int(ts.timestamp() * 1000)
    elif isinstance(ts, (int, float)):
        ts_millis = int(ts)
    elif isinstance(ts, str):
        try:
            dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            ts_millis = int(dt.timestamp() * 1000)
        except Exception:
            pass

    inner = dict(data.get("message") or {})
    if ts_millis is not None and inner:
        inner["createdAt"] = ts_millis

    return {
        "messageId": data.get("messageId", ""),
        "senderId": data.get("senderId", ""),
        "receiverId": data.get("receiverId", ""),
        "message": inner,
        "timestamp": ts_iso,
        "type": _normalize_message_type(str(data.get("type", "text"))),
        "status": data.get("status", "sent"),
    }


def handle_chat(settings: Settings, body: dict[str, Any]) -> str:
    request_type = body.get("request_type", "get")
    data_type = body.get("data_type", "conversation")
    sender = body.get("sender") or {}
    sender_id = str(sender.get("id", "")).strip()

    if not sender_id:
        log.warning("Chat request missing sender.id")
        return "false"

    if request_type == "get" and data_type == "conversation":
        return _get_conversations(settings, sender_id)

    if request_type == "get" and data_type == "contacts":
        return _get_contacts(settings, sender_id)

    if request_type == "get" and data_type == "chat":
        chat_id = str(body.get("chatId", "")).strip()
        receiver = body.get("receiver") or {}
        return _get_messages(settings, chat_id, sender, receiver)

    if request_type == "post" and data_type == "chat":
        action = str(body.get("action", "")).strip()
        if action in ("read", "mark_read"):
            chat_id = str(body.get("chatId", "")).strip()
            receiver = body.get("receiver") or {}
            receiver_id = str(receiver.get("id", "")).strip()
            chat_id = _resolve_chat_id(settings, chat_id, sender_id, receiver_id) or ""
            if chat_id:
                try:
                    db().collection(settings.conversations_collection).document(chat_id).set(
                        {"unreadCount": {sender_id: 0}},
                        merge=True,
                    )
                    log.info("Marked chat %s as read for %s", chat_id, sender_id)
                    return json.dumps({"ok": True, "chatId": chat_id})
                except Exception as error:
                    log.warning("Failed to mark chat %s as read: %s", chat_id, error)
        return _post_message(settings, body)

    log.warning("Unhandled chat request: %s / %s", request_type, data_type)
    return "[]"


def _get_conversations(settings: Settings, sender_id: str) -> str:
    query = (
        db()
        .collection(settings.conversations_collection)
        .where(filter=FieldFilter("participantIds", "array_contains", sender_id))
    )
    items = [
        _serialize_conversation(doc.id, doc.to_dict() or {})
        for doc in query.stream()
    ]
    log.info("Conversations for %s: %d", sender_id, len(items))
    return json.dumps(items)


def _get_contacts(settings: Settings, sender_id: str) -> str:
    """All users except the logged-in account."""
    contacts = []
    for doc in db().collection(settings.users_collection).stream():
        if doc.id == sender_id:
            continue
        data = doc.to_dict() or {}
        contacts.append(user_doc_to_json(doc.id, data))

    contacts.sort(key=lambda c: str(c.get("name", "")).lower())
    log.info("Contacts for %s: %d", sender_id, len(contacts))
    return json.dumps(contacts)


def _get_messages(
    settings: Settings,
    chat_id: str,
    sender: dict[str, Any],
    receiver: dict[str, Any],
) -> str:
    sender_id = str(sender.get("id", "")).strip()
    receiver_id = str(receiver.get("id", "")).strip()
    chat_id = _resolve_chat_id(settings, chat_id, sender_id, receiver_id) or ""

    if not chat_id:
        return "[]"

    # Reset unreadCount for the viewing user in Firestore
    if sender_id:
        try:
            db().collection(settings.conversations_collection).document(chat_id).set(
                {"unreadCount": {sender_id: 0}},
                merge=True,
            )
            log.info("Reset unreadCount for %s in chat %s", sender_id, chat_id)
        except Exception as error:
            log.warning("Failed to reset unreadCount for %s in %s: %s", sender_id, chat_id, error)

    ref = (
        db()
        .collection(settings.conversations_collection)
        .document(chat_id)
        .collection(settings.messages_subcollection)
    )

    try:
        docs = list(ref.order_by("timestamp").stream())
    except Exception as error:
        log.warning("order_by timestamp failed (%s), sorting in memory", error)
        docs = list(ref.stream())
        docs.sort(
            key=lambda doc: iso_timestamp((doc.to_dict() or {}).get("timestamp"))
        )

    messages = [_serialize_message(doc.to_dict() or {}) for doc in docs]
    log.info("Messages chatId=%s count=%d", chat_id, len(messages))
    return json.dumps(messages)


def _post_message(settings: Settings, body: dict[str, Any]) -> str:
    message = body.get("message")
    if not message:
        return json.dumps({"ok": False, "error": "missing message"})

    sender = body.get("sender") or {}
    receiver = body.get("receiver") or {}
    sender_id = str(sender.get("id", "")).strip()
    receiver_id = str(receiver.get("id", "")).strip()
    chat_id = str(body.get("chatId", "")).strip()

    existing = _resolve_chat_id(settings, chat_id, sender_id, receiver_id)
    msg_type = _to_firestore_message_type(str(message.get("type") or "text"))
    preview = _message_preview(message, msg_type)

    if existing:
        conv_ref = db().collection(settings.conversations_collection).document(existing)
        chat_id = existing
    else:
        conv_ref = db().collection(settings.conversations_collection).document()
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
                "lastMessage": preview,
                "lastMessageTimestamp": SERVER_TIMESTAMP,
                "unreadCount": {sender_id: 0, receiver_id: 0},
            }
        )

    message_id = str(message.get("messageId") or uuid.uuid4())
    stored = {
        "messageId": message_id,
        "senderId": str(message.get("senderId") or sender_id),
        "receiverId": str(message.get("receiverId") or receiver_id),
        "message": message.get("message") or message,
        "timestamp": SERVER_TIMESTAMP,
        "type": msg_type,
        "status": str(message.get("status") or "sent"),
    }

    conv_ref.set(
        {
            "chatId": chat_id,
            "lastMessage": preview,
            "lastMessageTimestamp": SERVER_TIMESTAMP,
            "unreadCount": {receiver_id: Increment(1), sender_id: 0},
        },
        merge=True,
    )

    conv_ref.collection(settings.messages_subcollection).document(message_id).set(stored)
    log.info("Saved message chatId=%s messageId=%s", chat_id, message_id)
    return json.dumps({"ok": True, "chatId": chat_id})


def _message_preview(message: dict[str, Any], msg_type: str) -> str:
    inner = message.get("message") or message
    if _normalize_message_type(msg_type) == "text":
        return str(inner.get("text", ""))[:200]
    return f"[{_normalize_message_type(msg_type)}]"
