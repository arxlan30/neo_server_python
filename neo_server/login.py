from __future__ import annotations

import logging
from typing import Any

from neo_server.config import Settings
from neo_server.firebase_client import find_user_by_neo_id
from neo_server.util import format_login_response

log = logging.getLogger("neo_server.login")


def handle_login(settings: Settings, body: dict[str, Any]) -> str:
    neo_id = str(body.get("neo_id", "")).strip()
    pin = str(body.get("pin", "")).strip()

    if not neo_id or not pin:
        log.warning("Login rejected: missing neo_id or pin")
        return "false"

    match = find_user_by_neo_id(settings, neo_id)
    if match is None:
        log.warning("Login failed: unknown neo_id=%s", neo_id)
        return "false"

    doc_id, data = match
    stored_pin = str(data.get(settings.user_pin_field, "")).strip()
    if stored_pin != pin:
        log.warning("Login failed: wrong pin for neo_id=%s", neo_id)
        return "false"

    user = {**data, "docId": doc_id, "neo_id": neo_id, "pin": pin}
    log.info("Login OK neo_id=%s docId=%s", neo_id, doc_id)
    return format_login_response(user)
