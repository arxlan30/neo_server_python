from __future__ import annotations

from typing import Any


def format_login_response(user: dict[str, Any]) -> str:
    """Legacy login body expected by LoginViewmodel.parseMapFromString()."""

    def field(key: str, default: str = "") -> str:
        value = user.get(key, default)
        if value is None:
            return default
        return str(value).replace(",", " ").replace(": ", " ")

    doc_id = field("docId") or field("id")
    parts = [
        f"docId: {doc_id}",
        f"name: {field('name')}",
        f"neo_id: {field('neo_id')}",
        f"pin: {field('pin')}",
        f"image: {field('image')}",
        f"role: {field('role', 'user')}",
        f"about: {field('about')}",
        f"network_name: {field('network_name')}",
        f"registered_by: {field('registered_by', 'self')}",
    ]
    return "{" + ", ".join(parts) + "}"


def user_doc_to_json(doc_id: str, data: dict[str, Any]) -> dict[str, Any]:
    return {
        "docId": doc_id,
        "name": data.get("name", ""),
        "neo_id": data.get("neo_id", ""),
        "pin": data.get("pin", ""),
        "image": data.get("image", ""),
        "role": data.get("role", "user"),
        "about": data.get("about", ""),
        "network_name": data.get("network_name", ""),
        "registered_by": data.get("registered_by", "self"),
        "recovery_pass": data.get("recovery_pass", ""),
    }


def iso_timestamp(value: Any) -> str:
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)
